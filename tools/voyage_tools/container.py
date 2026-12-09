"""Pack a fresh staged package set and reopen it from the resulting IoStore."""

from pathlib import Path
import re
import shutil

from .assets import inspect_asset, inventory, mappings, virtual_path
from .archive import Layout
from .build import BuildRun, _check_tree
from .game import Game
from .native import retoc, write


def pack(run: BuildRun, game: Game, packages: list[str], *, layout=None, script_objects=False):
    work = run.scratch / "pack"
    paths = {virtual_path(package) for package in packages}
    if not paths or len({p.casefold() for p in paths}) != len(packages):
        raise ValueError(f"Expected unique packages: {packages}")
    _check_tree(run.stage)
    bases = [p.removesuffix(".uasset") for p in paths]
    required = {p + ext for p in bases for ext in (".uasset", ".uexp")}
    allowed = required | {p + ext for p in bases for ext in (".ubulk", ".uptnl", ".m.ubulk")}
    actual = {p.relative_to(run.stage).as_posix() for p in run.stage.rglob("*") if p.is_file()}
    if not required <= actual <= allowed:
        raise ValueError(f"Invalid stage: missing {required - actual}, unexpected {actual - allowed}")
    if script_objects:
        metadata = work / "metadata"
        metadata.mkdir(parents=True)
        retoc(work / "extract", "to-legacy", "--version", "UE5_8", "--no-assets", "--no-shaders",
              game.root / "Voyage/Content/Paks/global.utoc", metadata)
        files = [p for p in metadata.rglob("*") if p.is_file()]
        if len(files) != 1 or files[0].name != "scriptobjects.bin" or not files[0].stat().st_size:
            raise ValueError(f"Invalid script object extraction: {metadata}")
        shutil.copyfile(files[0], run.stage / files[0].name)
    run.output.mkdir()
    container = run.output / ((layout or Layout(run.mod.name)).stem + ".utoc")
    retoc(work / "encode", "to-zen", "--version", "UE5_8", run.stage, container)
    for ext in (".pak", ".ucas", ".utoc"):
        if not container.with_suffix(ext).stat().st_size:
            raise ValueError(f"Empty companion {ext} for {container}")
    if retoc(work / "verify", "verify", container).strip() != "verified":
        raise ValueError(f"Container did not verify: {container}")
    listing = retoc(work / "list", "list", "--path", container)
    entries = []
    for row in listing.splitlines():
        match = re.fullmatch(r".*?\s+[0-9a-fA-F]{22,24}\s+(\w+)\s+(.+?)\s*", row)
        if not match:
            raise ValueError(f"Unknown container row: {row}")
        if match[1] == "ExportBundleData":
            entries.append(match[2].replace("\\", "/").removeprefix("../../../"))
    if sorted(entries) != sorted(paths) or inventory(game, work / "catalog", container) != paths:
        raise ValueError(f"Packed packages differ from {paths}: {entries}. See {work}")
    report = dict(status="passed", packageCount=len(entries), packageSetMatches=True,
                  packages=sorted(entries), container=str(container))
    write(run.output / "container-validation.json", report)
    return report, container


def reopen(run: BuildRun, game: Game, container: Path, package: str) -> list[dict]:
    return inspect_asset(game, run.scratch / "inspection" / package[6:], package,
                         mappings(game.steam_build_id), container)
