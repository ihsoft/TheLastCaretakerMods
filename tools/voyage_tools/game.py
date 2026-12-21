"""Installed Voyage identity and the mod's accepted Steam build."""

from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cached_property
import json
from pathlib import Path
import re
import sys

from .paths import ToolPaths
from .reflection import Mappings, Schema


def _build_id(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch(r"[0-9]+", value) is not None


def _installed_build(root: Path) -> str:
    manifest = root.parent.parent / "appmanifest_1783560.acf"
    # Steam also writes nested build IDs and a pending TargetBuildID.
    # Only read scalar fields directly inside AppState.
    tokens = iter(re.findall(r'"(?:\\.|[^"\\])*"|[{}]', manifest.read_text(encoding="utf-8-sig")))
    if next(tokens, None) != '"AppState"' or next(tokens, None) != "{":
        raise ValueError(f"Missing Steam AppState in {manifest}")
    fields = {}
    depth = 1
    for key in tokens:
        if key == "}":
            depth -= 1
            if depth == 0:
                break
            continue
        value = next(tokens, None)
        if key == "{" or value in (None, "}"):
            raise ValueError(f"Malformed Steam AppState in {manifest}")
        if value == "{":
            depth += 1
        elif depth == 1:
            name = key[1:-1]
            if name in fields:
                raise ValueError(f"Duplicate {name} in {manifest}")
            fields[name] = value[1:-1]
    if depth or next(tokens, None) is not None:
        raise ValueError(f"Malformed Steam AppState in {manifest}")
    if fields.get("appid") != "1783560" or fields.get("installdir", "").casefold() != root.name.casefold():
        raise ValueError(f"Steam manifest {manifest} does not identify {root}")
    build = fields.get("buildid")
    if not _build_id(build):
        raise ValueError(f"Missing or invalid Steam build ID in {manifest}")
    return build


@dataclass(frozen=True)
class BuildCheck:
    pinned: str
    actual: str
    ignored_mismatch: bool


class BuildMismatch(ValueError):
    def __init__(self, mod: Path, pinned: str, actual: str):
        self.pinned = pinned
        self.actual = actual
        super().__init__(
            f"Installed Steam build {actual} differs from {pinned} for {mod}."
        )


@dataclass(frozen=True)
class Game:
    root: Path
    steam_build_id: str
    captured_at_utc: datetime

    @classmethod
    def open(cls, paths: ToolPaths | None = None, *, game_root: Path | None = None) -> "Game":
        paths = paths or ToolPaths.load()
        root = paths.require("game_root", override=game_root)
        exe = root / "Voyage/Binaries/Win64/VoyageSteam-Win64-Shipping.exe"
        paks = root / "Voyage/Content/Paks"
        if not exe.is_file():
            raise FileNotFoundError(f"Voyage executable not found: {exe}")
        if not paks.is_dir():
            raise FileNotFoundError(f"Voyage Paks directory not found: {paks}")
        return cls(root, _installed_build(root), datetime.now(UTC))

    @cached_property
    def reflection(self) -> Mappings:
        return Mappings.for_build(self.steam_build_id)

    @property
    def classes(self) -> dict[str, Schema]:
        return self.reflection.classes

    @property
    def enums(self) -> dict[str, dict[int, str]]:
        return self.reflection.enums

    def open_assets(self, container: Path | None = None, *, catalog_only=False):
        """Read stock packages or only the named mod's packages with stock dependencies."""
        from .inspection import open_assets
        return open_assets(self, container, catalog_only=catalog_only)

    def open_paks(self, container: Path | None = None, *, key_folder: str = "Latest"):
        """Read stock PAKs or one selected archive without loading game packages."""
        from .paks import open_paks
        return open_paks(self, container, key_folder=key_folder)

    def check_version(self, mod: Path, *, ignore_pinned_game_version: bool = False) -> BuildCheck:
        manifest = mod / "game-build.json"
        try:
            data = json.loads(manifest.read_text(encoding="utf-8-sig"))
        except ValueError as error:
            raise ValueError(f"Cannot read {manifest}: {error}") from error
        if (
            not isinstance(data, dict)
            or set(data) != {"schemaVersion", "pinnedSteamBuildId"}
            or type(data["schemaVersion"]) is not int
            or data["schemaVersion"] != 1
            or not _build_id(data["pinnedSteamBuildId"])
        ):
            raise ValueError(f"Invalid mod game build manifest: {manifest}")
        pinned = data["pinnedSteamBuildId"]
        mismatch = pinned != self.steam_build_id
        if mismatch and not ignore_pinned_game_version:
            raise BuildMismatch(mod, pinned, self.steam_build_id)
        if mismatch:
            print(f"Warning: {mod.name} was tested on Steam build {pinned}. "
                  f"Using installed build {self.steam_build_id}. In-game verification required.",
                  file=sys.stderr)
        return BuildCheck(pinned, self.steam_build_id, mismatch)
