"""Pack a fresh staged package set and reopen it from the resulting IoStore."""

from collections.abc import Iterable
from pathlib import Path

from tools.AssetPackaging import pak_files
from tools.UnrealEditorSupport.host import current_host
from tools.unreal_coordination import engine_slot

from .assets import inventory, virtual_path
from .archive import Layout
from .build import BuildRun, _check_tree, _unlinked
from .game import Game
from .native import run_tool, write
from .paks import open_pak
from .paths import ToolPaths
from . import iostore


def create_pak(files: Iterable[tuple[Path, str]], output: Path, *, engine: Path | None = None):
    """Create a PAK from (source, mount path) pairs and verify its mounted contents."""
    exe = current_host().unreal_pak(engine or ToolPaths.load().require("engine_root"))
    request = pak_files.prepare(files, output)
    pak = Path(request["pakPath"])
    output = pak.parent
    run_tool(output / "create", exe, pak, "-Create=" + str(output / "response.txt"), "-Dest=../../../",
             timeout=120)
    with open_pak(pak) as reader:
        result = pak_files.verify(request, reader)
    write(Path(result["reportPath"]), result)
    return result


def _mounted(package):
    if package.startswith("/Game/"):
        return virtual_path(package)
    path = package.replace("\\", "/").removeprefix("../../../")
    if ("/" not in path or not path.endswith((".uasset", ".umap")) or "|" in path
            or any(p in ("", ".", "..") for p in path.split("/"))):
        raise ValueError(f"Expected a mounted package path: {package}")
    return path


def _check_container(container: Path):
    if container.suffix.lower() != ".utoc":
        raise ValueError(f"Expected a .utoc file: {container}")
    for path in (container, container.with_suffix(".ucas")):
        _unlinked(path)
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f"Missing or empty container file: {path}")


def verify_container(container: Path, expected: Iterable[str] | None = None, *,
                     game: Game | None = None, compare: Path | None = None):
    """Standalone diagnostic without a Cook manifest, staging tree or game."""
    from . import retoc
    from .cli import inspection_output

    work = inspection_output("container")
    container = container.absolute()
    _check_container(container)
    if compare is not None:
        compare = compare.absolute()
        _check_container(compare)
    entries = retoc.verified_packages(container, compare)
    work.mkdir(parents=True, exist_ok=True)
    report = _inventory_report(container, entries, expected, work)
    if compare is not None:
        report["identicalChunkPayloadsTo"] = str(compare)
    if game is not None and inventory(game, container) != set(entries):
        raise ValueError(f"CUE4Parse and retoc disagree about {container}. See {work}")
    report["reportPath"] = str(work / "container-validation.json")
    write(Path(report["reportPath"]), report)
    return report


def _inventory_report(container, entries, expected, work):
    entries = sorted(entries)
    if not entries or len(set(map(str.casefold, entries))) != len(entries):
        raise ValueError(f"Missing or duplicate packages in {container}. See {work}")
    if expected is not None:
        paths = [_mounted(p) for p in expected]
        if not paths or len(set(map(str.casefold, paths))) != len(paths):
            raise ValueError("Expected a nonempty list of unique packages")
        if entries != sorted(paths):
            missing, extra = sorted(set(paths) - set(entries)), sorted(set(entries) - set(paths))
            report = work / "package-mismatch.json"
            write(report, dict(missing=missing, unexpected=extra))
            raise ValueError(f"Package mismatch: {len(missing)} missing, {len(extra)} unexpected. See {report}")
    return dict(status="passed", packageCount=len(entries), packageSetMatches=True if expected is not None else None,
                packages=entries, container=str(container))


def pack(run: BuildRun, game: Game, packages: list[str], *, engine: Path, layout=None,
         metadata: Path | None = None, additions=()):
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
    files = actual - {p + ".uexp" for p in bases}
    if any(not (run.stage / p).stat().st_size for p in actual):
        raise ValueError(f"Empty staged input in {run.stage}")
    run.output.mkdir()
    container = run.output / ((layout or Layout(run.mod.name)).stem + ".utoc")
    with engine_slot(f"Pack {run.mod.name} IoStore"):
        native = iostore.encode(engine, game, run.stage, container, work, packages,
                                set(additions), metadata, files)
    _check_container(container)
    report = _inventory_report(container, inventory(game, container), paths, work)
    report["unrealPak"] = native
    write(run.output / "container-validation.json", report)
    return report, container
