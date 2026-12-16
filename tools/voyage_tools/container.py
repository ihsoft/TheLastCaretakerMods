"""Pack a fresh staged package set and reopen it from the resulting IoStore."""

from pathlib import Path
import shutil

from .assets import inventory, virtual_path
from .archive import Layout
from .build import BuildRun, _check_tree
from .game import Game
from .native import write
from . import retoc


def pack(run: BuildRun, game: Game, packages: list[str], *, layout=None, script_objects=False):
    work = run.scratch / "pack"
    paths = {virtual_path(package) for package in packages}
    if not paths or len({p.casefold() for p in paths}) != len(packages):
        raise ValueError(f"Expected unique packages: {packages}")
    _check_tree(run.stage)
    bases = [p.removesuffix(".uasset") for p in paths]
    paths = {p + (".umap" if (run.stage / (p + ".umap")).is_file() else ".uasset") for p in bases}
    required = paths | {p + ".uexp" for p in bases}
    allowed = required | {p + ext for p in bases for ext in (".ubulk", ".uptnl", ".m.ubulk")}
    actual = {p.relative_to(run.stage).as_posix() for p in run.stage.rglob("*") if p.is_file()}
    if not required <= actual <= allowed:
        raise ValueError(f"Invalid stage: missing {required - actual}, unexpected {actual - allowed}")
    if script_objects:
        metadata = retoc.extract_script_objects(work / "extract", game.root / "Voyage/Content/Paks/global.utoc",
                                                work / "metadata")
        shutil.copyfile(metadata, run.stage / metadata.name)
    run.output.mkdir()
    container = run.output / ((layout or Layout(run.mod.name)).stem + ".utoc")
    retoc.encode(work / "encode", run.stage, container)
    retoc.verify(work / "verify", container)
    entries = retoc.list_packages(work / "list", container)
    if sorted(entries) != sorted(paths) or inventory(game, container) != paths:
        raise ValueError(f"Packed packages differ from {paths}: {entries}. See {work}")
    report = dict(status="passed", packageCount=len(entries), packageSetMatches=True,
                  packages=sorted(entries), container=str(container))
    write(run.output / "container-validation.json", report)
    return report, container
