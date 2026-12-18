"""Exact stock extraction and inspection of explicitly selected Voyage packages."""

from dataclasses import dataclass
from pathlib import Path
import re
import struct

from .build import BuildRun
from .game import Game
from .native import BIN, read, write
from . import retoc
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

    def copy_package(self, destination: str, target: Path) -> None:
        """Move an equal-length package path without renaming any exports."""
        virtual_path(destination)
        old, new = self.package.encode("ascii"), destination.encode("ascii")
        header, payload = self.header.read_bytes(), self.read_export()
        if (len(old) != len(new) or header.count(old) != 2 or old in payload
                or new in header or new in payload):
            raise ValueError(f"Unsafe package-only relocation: {self.package} -> {destination}")
        relocated = header.replace(old, new)
        if old in relocated or relocated.count(new) != 2:
            raise ValueError(f"Unexpected relocated package header: {destination}")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.with_suffix(".uasset").write_bytes(relocated)
        target.with_suffix(".uexp").write_bytes(payload)


def stock_path(package: str) -> str:
    """Resolve a game package or a stock content plugin as an extraction input."""
    if package.startswith("/Game/"):
        return virtual_path(package)
    match = re.fullmatch(r"/([A-Za-z0-9_]+)/((?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+)", package)
    if not match:
        raise ValueError(f"Invalid stock package: {package}")
    return f"Voyage/Plugins/{match[1]}/Content/{match[2]}.uasset"


def virtual_path(package: str) -> str:
    if not re.fullmatch(r"/Game/(?:[A-Za-z0-9_]+/)*[A-Za-z0-9_]+", package):
        raise ValueError(f"Expected a /Game package without extension: {package}")
    return "Voyage/Content/" + package[6:] + ".uasset"


REQUIRED_NAMES = ("EModuleResourceType", "VoyageInGameBoatWidget",
                  "VoyageModuleSocketViewComponent", "Diesel")


def validate_mapping(file: Path, meta: dict, build=None, required=REQUIRED_NAMES):
    data = file.read_bytes()
    if meta.get("kind") != "Voyage reflection mappings" or (
            build is not None and str(meta.get("steamBuildId")) != build):
        raise ValueError(f"Wrong mapping kind or build for {file}")
    if (len(data) < 16 or data[:8] != struct.pack("<HBiB", 0x30C4, 4, 0, 0)
            or len(data) != meta.get("mappingLength")
            or struct.unpack_from("<II", data, 8) != (len(data)-16, len(data)-16)
            or len(data)-16 < 1024*1024):
        raise ValueError(f"Invalid uncompressed USMAP or manifest length: {file}")
    missing = [name for name in required if data.find(name.encode(), 16) < 0]
    if missing:
        raise ValueError(f"Missing reflected names in {file}: {missing}")
    return dict(mappingsPath=str(file.resolve()), length=len(data), usmapVersion=data[2],
                compressionMethod=data[7], decompressedPayloadLength=len(data)-16,
                steamBuildId=str(meta["steamBuildId"]), requiredNames=required)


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
        try:
            validate_mapping(file, meta, build)
        except ValueError as error:
            failures.append(str(error))
            continue
        return file
    raise ValueError(f"No valid reviewed mappings for Steam build {build}: {failures}")


CUE_ORIGIN = "https://github.com/ihsoft/CUE4Parse.git"
CUE_UPSTREAM = "https://github.com/FabianFG/CUE4Parse.git"
BCL_MEMORY = "11.0.0"


def cue_bundle(folder: Path = BIN / "CUE4Parse") -> Path:
    if not (folder / "publish-manifest.json").is_file():
        raise FileNotFoundError(f"Missing CUE4Parse in {folder}. Run python -m tools.voyage_tools.prepare")
    cue = read(folder / "publish-manifest.json")
    actual = {p.name: p.stat().st_size for p in folder.iterdir() if p.is_file() and p.name != "publish-manifest.json"}
    native = {name for name in actual if "cue4parse-natives" in name.lower()}
    if (cue["kind"] != "Voyage canonical CUE4Parse bundle" or type(cue["nativeBackend"]) is not bool
            or not cue.get("sourceCommit") or not cue.get("upstreamBaseCommit")
            or cue["sourceRepository"] != CUE_ORIGIN or cue["upstreamRepository"] != CUE_UPSTREAM
            or cue["microsoftBclMemoryVersion"] != BCL_MEMORY or cue["targetFramework"] != "net10.0"
            or not {"CUE4Parse.dll", "Newtonsoft.Json.dll", "Microsoft.Bcl.Memory.dll"} <= actual.keys()
            or native != ({"CUE4Parse-Natives.dll"} if cue["nativeBackend"] else set())
            or len(actual) != len(cue["files"]) or actual != {f["path"]: f["length"] for f in cue["files"]}):
        raise ValueError(f"Invalid CUE4Parse publication: {folder}")
    return folder


def uasset_api_bundle(folder: Path = BIN / "UAssetAPI") -> Path:
    """Check the optional managed writer used by custom cooked edits."""
    manifest = folder / "publish-manifest.json"
    setup = "Run python -m tools.voyage_tools.prepare uassetapi"
    if not manifest.is_file():
        raise FileNotFoundError(f"Missing UAssetAPI at {folder}. {setup}")
    try:
        meta = read(manifest)
        files = {f["path"]: f["length"] for f in meta["files"]}
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError(f"Invalid UAssetAPI manifest: {manifest}. {setup}") from error
    actual = {p.name: p.stat().st_size for p in folder.iterdir() if p.is_file() and p != manifest}
    if (meta.get("kind") != "Voyage canonical UAssetAPI bundle" or meta.get("targetFramework") != "net10.0"
            or not {"UAssetAPI.dll", "ZstdSharp.dll", "Newtonsoft.Json.dll"} <= actual.keys()
            or len(meta["files"]) != len(files) or files != actual):
        raise ValueError(f"Invalid UAssetAPI publication: {folder}. {setup}")
    return folder


def load_uasset_api():
    """Use the same CoreCLR and JSON runtime as in-process stock inspection."""
    from .inspection import load_coreclr
    folder = uasset_api_bundle()
    load_coreclr()
    from System.Reflection import Assembly
    for library in ("ZstdSharp", "UAssetAPI"):
        path = folder / (library + ".dll")
        assembly = Assembly.LoadFrom(str(path))
        if library == "UAssetAPI" and Path(assembly.Location) != path:
            raise RuntimeError(f"Unexpected UAssetAPI: {assembly.Location}")


def inventory(game: Game, container: Path | None = None) -> set[str]:
    from .inspection import open_assets

    with open_assets(game, container, catalog_only=True) as reader:
        return reader.inventory()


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
    with game.open_assets() as reader:
        return {package: extract_package(reader, folder, package, i) for i, package in enumerate(packages)}


def extract_package(reader, folder: Path, package: str, index: int = 0) -> StockAsset:
    virtual = stock_path(package)
    objects = reader.load(package).objects
    selected = reader.containers
    output = folder / str(index)
    retoc.extract_package(folder / f"extract-{index}", selected, package, output)
    header = output / virtual
    export = header.with_suffix(".uexp")
    if not all(p.is_file() and p.stat().st_size for p in (header, export)):
        raise ValueError(f"Missing extracted stock package: {header}")
    write(output / "extraction-manifest.json", dict(source="Game", steamBuildId=reader.steam_build_id,
          selectedContainers=list(map(str, selected)), virtualPath=virtual))
    return StockAsset(package, header, export, objects, reader.mapping)
