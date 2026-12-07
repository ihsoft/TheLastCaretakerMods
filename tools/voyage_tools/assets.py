"""Exact stock extraction and inspection of explicitly selected Voyage packages."""

from dataclasses import dataclass
from pathlib import Path
import re
import struct

from .build import BuildRun
from .game import Game
from .native import BIN, read, retoc, run_tool, write
from .paths import REPO


@dataclass(frozen=True)
class StockAsset:
    package: str
    header: Path
    export: Path
    objects: list[dict]
    mappings: Path

    def read_export(self) -> bytes:
        return self.export.read_bytes()


def virtual_path(package: str) -> str:
    if not re.fullmatch(r"/Game/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+", package):
        raise ValueError(f"Expected a /Game package without extension: {package}")
    return "Voyage/Content/" + package[6:] + ".uasset"


def mappings(build: str, registry: Path = REPO / "mappings/Voyage") -> Path:
    candidates = []
    for path in registry.rglob("mapping-manifest.json"):
        meta = read(path)
        if meta.get("kind") == "Voyage reflection mappings" and str(meta.get("steamBuildId")) == build:
            candidates.append((meta.get("generatedAtUtc", ""), path.parent, meta))
    failures = []
    for _, folder, meta in sorted(candidates, reverse=True):
        file = folder / (meta.get("mappingFile") or "Mappings.usmap")
        if file.parent != folder or not file.is_file():
            failures.append(str(file))
            continue
        data = file.read_bytes()
        if (len(data) < 16 or data[:2] != b"\xc4\x30" or data[3] or len(data) != meta["mappingLength"]
                or struct.unpack_from("<II", data, 8) != (len(data)-16, len(data)-16)
                or len(data)-16 < 1024*1024):
            failures.append(f"Invalid uncompressed USMAP or manifest length: {file}")
            continue
        missing = [key for key in (b"EModuleResourceType", b"VoyageInGameBoatWidget",
                                    b"VoyageModuleSocketViewComponent", b"Diesel") if key not in data[16:]]
        if missing:
            failures.append(f"Missing reflected names in {file}: {missing}")
            continue
        return file
    raise ValueError(f"No valid reviewed mappings for Steam build {build}: {failures}")


def _inspector() -> Path:
    exe = BIN / "VoyageAssetInspector.exe"
    meta = read(BIN / "VoyageAssetInspector.publish-manifest.json")
    if (meta["schemaVersion"] not in (1, 2) or meta["kind"] != "Voyage canonical AssetInspector"
            or meta["runtimeIdentifier"] != "win-x64" or meta["selfContained"] or not meta["singleFile"]
            or meta["length"] != exe.stat().st_size):
        raise ValueError(f"Invalid Inspector publication: {exe}")
    folder = BIN / "CUE4Parse"
    cue = read(folder / "publish-manifest.json")
    actual = {p.name: p.stat().st_size for p in folder.iterdir() if p.is_file() and p.name != "publish-manifest.json"}
    if (cue["kind"] != "Voyage canonical CUE4Parse bundle" or cue["nativeBackend"]
            or cue["sourceRepository"] != "https://github.com/ihsoft/CUE4Parse.git"
            or cue["upstreamRepository"] != "https://github.com/FabianFG/CUE4Parse.git"
            or cue["microsoftBclMemoryVersion"] != "10.0.11" or "CUE4Parse.dll" not in actual
            or len(actual) != len(cue["files"]) or actual != {f["path"]: f["length"] for f in cue["files"]}):
        raise ValueError(f"Invalid CUE4Parse publication: {folder}")
    return exe


def _query(game: Game, folder: Path, query: str, mapping: Path | None, container: Path | None):
    mode = "Game" if container is None else ("ModOnly" if query == "list:" else "Mod")
    run_tool(folder, _inspector(), game.root / "Voyage/Content/Paks", query, folder,
             mapping or "-", "UE5_8", "-", mode, container or "-", memory=4096, timeout=120)
    return (folder / "matches.txt").read_text(encoding="utf-8-sig").splitlines()


def inventory(game: Game, folder: Path, container: Path | None = None) -> set[str]:
    paths = _query(game, folder, "list:", None, container)
    if not paths:
        raise ValueError(f"Empty package inventory: {folder}")
    return set(paths)


def inspect_asset(game: Game, folder: Path, package: str, mapping: Path,
                  container: Path | None = None) -> list[dict]:
    virtual = virtual_path(package)
    matches = _query(game, folder, virtual, mapping, container)
    if not matches or set(matches) != {virtual} or (container is None and len(matches) != 1):
        raise ValueError(f"Expected exactly {virtual} in {folder}")
    objects = read(folder / (virtual.replace("/", "_").replace(".", "_") + ".json"))
    errors = folder / "errors.txt"
    if errors.is_file() and errors.stat().st_size:
        detail = errors.read_text(encoding="utf-8-sig")
        if not detail.startswith(virtual) or "DecompileBlueprintToPseudo" not in detail:
            raise ValueError(f"Inspector failed for {virtual}: {errors}")
    if not isinstance(objects, list) or not objects or not all(isinstance(o, dict) for o in objects):
        raise ValueError(f"Expected inspected export objects for {package}")
    write(folder / "source.json", dict(steamBuildId=game.steam_build_id, virtualPath=virtual,
          mappingsPath=str(mapping), container=str(container) if container else None))
    return objects


def stock_containers(game: Game) -> list[Path]:
    paks = game.root / "Voyage/Content/Paks"
    chunks = sorted((p for p in paks.iterdir() if re.fullmatch(
        r"pakchunk[0-9]+(?:optional)?-Windows\.utoc", p.name, re.I)), key=lambda p: p.name.lower(), reverse=True)
    if not chunks or not (paks / "global.utoc").is_file():
        raise ValueError(f"Missing stock containers: {paks}")
    return [paks / "global.utoc", *chunks]


def extract_stock(game: Game, run: BuildRun, packages: list[str]) -> dict[str, StockAsset]:
    return extract_packages(game, run.scratch / "stock", packages)


def extract_packages(game: Game, folder: Path, packages: list[str]) -> dict[str, StockAsset]:
    if not packages or len(set(map(str.casefold, packages))) != len(packages):
        raise ValueError("Expected distinct stock packages")
    mapping = mappings(game.steam_build_id)
    selected = stock_containers(game)
    selection = [arg for p in selected for arg in ("--include-container", p)]
    assets = {}
    for i, package in enumerate(packages):
        virtual = virtual_path(package)
        objects = inspect_asset(game, folder / f"inspect-{i}", package, mapping)
        output = folder / str(i)
        retoc(folder / f"extract-{i}", "to-legacy", "--version", "UE5_8", "--filter", package[6:],
              "--no-shaders", *selection, selected[0].parent, output)
        header = output / virtual
        export = header.with_suffix(".uexp")
        if not all(p.is_file() and p.stat().st_size for p in (header, export)):
            raise ValueError(f"Missing extracted stock package: {header}")
        write(output / "extraction-manifest.json", dict(source="Game", steamBuildId=game.steam_build_id,
              selectedContainers=list(map(str, selected)), virtualPath=virtual))
        assets[package] = StockAsset(package, header, export, objects, mapping)
    return assets
