"""Disposable copies and editor checks for maintained Voyage projects."""

from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from uuid import uuid4

from tools.coordination.unreal import engine_slot
from tools.UnrealEditorSupport.host import current_host

from .build import BuildRun, _check_path, _check_tree
from .game import Game
from .primary_profile import editor_source
from .paths import REPO, ToolPaths

# Voyage ships Windows content even when a different host runs the editor.
COOK_TARGET = "Windows"


def cook_metadata(project: Path) -> Path:
    return project.parent / "Saved/Cooked" / COOK_TARGET / "Voyage/Metadata"


def enable_cooked_content(project: Path):
    """Allow an editor copy to resolve read-only, unversioned game packages."""
    config = project.parent / "Config/DefaultEngine.ini"
    config.parent.mkdir(exist_ok=True)
    settings = ("[/Script/UnrealEd.CookerSettings]\ncook.AllowCookedDataInEditorBuilds=True\n"
                "[ConsoleVariables]\ncook.AllowCookedDataInEditorBuilds=1\ns.AllowUnversionedContentInEditor=1\n")
    if not config.exists() or settings not in config.read_text(encoding="utf-8-sig"):
        with config.open("a", encoding="utf-8") as stream:
            stream.write("\n" + settings)


def _primary_asset_support(plugin: dict, origin: Path, target: Path, game: Game | None) -> None:
    """Supply the shared Voyage declaration before editor support snapshots its inputs."""
    module = origin.parent / "Source/Voyage"
    include = re.compile(rb'^[ \t]*#[ \t]*include[ \t]*"VoyagePrimaryAsset.h"', re.MULTILINE)
    if any(include.search(header.read_bytes()) for header in module.rglob("*.h")):
        profile = editor_source((game or Game.open()).steam_build_id)
        generated = target / "Intermediate/VoyagePrimaryAssets"
        generated.mkdir(parents=True)
        (generated / "VoyagePrimaryProfile.inl").write_text(profile, encoding="utf-8", newline="\n")
        for folder in (Path(__file__).with_name("primary_assets"), generated):
            plugin.setdefault("overlays", []).append({
                "source": str(folder.resolve()), "destination": "Source/Voyage",
            })


@dataclass(frozen=True)
class CookedProject:
    run: BuildRun
    project: Path
    engine: Path
    packages: tuple[str, ...]
    game: Game | None = None
    replacements: set[str] = field(default_factory=set, init=False, compare=False)

    def header(self, package: str) -> Path:
        from .assets import virtual_path
        if package not in self.packages:
            raise ValueError(f"Not staged: {package}")
        path = self.run.stage / virtual_path(package)
        headers = [p for p in (path, path.with_suffix(".umap")) if p.is_file()]
        if len(headers) != 1:
            raise ValueError(f"Expected one staged header for {package}")
        return headers[0]

    def replace_asset(self, package: str, header: Path):
        """Replace a cooked donor with a complete, separately serialized package."""
        target = self.header(package)
        if target.suffix != ".uasset" or header.suffix != ".uasset":
            raise ValueError(f"Expected an asset, not a map: {package}")
        for path in (target, header):
            if any(path.with_suffix(ext).exists() for ext in (".ubulk", ".uptnl", ".m.ubulk")):
                raise ValueError(f"Cannot replace an asset with bulk sidecars: {path}")
            if not path.is_file() or not path.with_suffix(".uexp").is_file():
                raise ValueError(f"Incomplete cooked asset: {path}")
        for ext in (".uasset", ".uexp"):
            shutil.copyfile(header.with_suffix(ext), target.with_suffix(ext))
        self.replacements.add(package)

    def extract_stock(self, *packages: str):
        from .assets import extract_packages
        return extract_packages(self.game, self.run.scratch / ("stock-" + uuid4().hex), list(packages))

    @property
    def registry(self):
        return self.project.parent / "Saved/Cooked" / COOK_TARGET / "Voyage/AssetRegistry.bin"


def _target(mod: Path, destination: Path) -> Path:
    repo = mod.parent.parent
    target = repo / destination
    if mod.name == ".." or mod.parent != repo / "mods" or (repo / "Tmp" / mod.name) not in target.parents:
        raise ValueError(f"Expected a fresh directory under Tmp/{mod.name}: {target}")
    _check_path(repo, mod)
    _check_path(repo, target)
    return target


def copy_project(mod: Path, destination: Path, *, project_file: Path | None = None,
                 empty_content: bool = False, game: Game | None = None, declarations=None) -> Path:
    target = _target(mod, destination)
    descriptor = project_file or mod / "Project/Voyage.uproject"
    if descriptor.name != "Voyage.uproject" or not descriptor.is_relative_to(mod):
        raise ValueError(f"Expected a mod-owned Voyage.uproject: {descriptor}")
    source = descriptor.parent
    _check_path(mod, source)
    entries = [p for p in source.iterdir() if p.name not in {
        ".gitignore", "Intermediate", "StockAssets.json"}]
    for p in entries:
        _check_tree(p)
        allowed = {"Content", "Config", "EditorSupport", "Tests"} if p.is_dir() else {
            "Voyage.uproject", "EditorSupport.json"}
        if p.name not in allowed:
            raise ValueError(f"Unexpected maintained project input: {p}")
    if not descriptor.is_file() or (not empty_content and not (source / "Content").is_dir()):
        raise ValueError(f"Missing Voyage.uproject or Content in {source}")

    def copied(path: Path) -> str:
        return str(target / path.relative_to(source) if path.is_relative_to(source) else path)

    declaration = source / "EditorSupport.json"
    target.mkdir(parents=True, exist_ok=False)
    if empty_content:
        (target / "Content").mkdir()
    for p in entries:
        if p == declaration or (empty_content and p.name == "Content"):
            continue
        if p.is_dir():
            shutil.copytree(p, target / p.name)
        else:
            shutil.copy2(p, target / p.name)
    # A refreshed header can add or remove a dependency on the primary asset base.
    if declarations:
        declarations.stage(target / descriptor.name)
    if declaration.is_file():
        support = json.loads(declaration.read_text(encoding="utf-8-sig"))
        if support.get("schema") != 1:
            raise ValueError(f"Unsupported editor support schema in {declaration}")
        for plugin in support["plugins"]:
            origin = Path(os.path.abspath(source / plugin["source"]))
            plugin["source"] = copied(origin)
            for overlay in plugin.get("overlays", []):
                overlay["source"] = copied(Path(os.path.abspath(origin.parent / overlay["source"])))
            _primary_asset_support(plugin, Path(plugin["source"]), target, game)
        (target / declaration.name).write_text(json.dumps(support, indent=2) + "\n", encoding="utf-8")
    if any((target / "Content").rglob("*.uexp")):
        enable_cooked_content(target / "Voyage.uproject")
    return target / "Voyage.uproject"


def prepare_blueprints(project: Path, engine: Path, workspace: Path):
    from tools.BlueprintText.blueprint_workspace import Workspace, lock, project_operation

    bpt = Workspace(workspace, engine)
    with lock(workspace.with_name(workspace.name + ".workspace.lock")), project_operation(project):
        return bpt.prepare(project)


def _prepare_test_reader(project: Path):
    """Give the disposable Voyage module BPT's file reader in place of the empty mirror."""
    from .declarations import HEADER, PROFILE, pending
    from .graph_declarations import validate_profile

    selection = project.parent / PROFILE
    if not selection.is_file():
        return
    profile = json.loads(selection.read_bytes())
    validate_profile(profile)
    owner = "VoyageEditorBlueprintFunctionLibrary"
    reader = f"{owner}.LoadFileToArray"
    if reader not in profile["members"]:
        return
    # UHT must see exactly one declaration of the reflected class.
    profile["members"].remove(reader)
    if any(key.partition(".")[0] == owner for key in profile["members"]):
        raise ValueError(f"The BPT test reader cannot supply other members of {owner} in {selection}")
    source = Path(__file__).resolve().parents[1] / f"BlueprintText/tests/fixtures/IniParser/EditorSupport/Source/Voyage/{owner}.h"
    target = (project.parent / HEADER).with_name(source.name)
    selection.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
    plan = pending(project, Game.open(), regenerate=True)
    if plan:
        plan.stage(project)
    with target.open("xb") as header:
        header.write(source.read_bytes())


def _check_editor_report(report: Path, returncode: int):
    log = report.with_name("editor.log")
    if not report.is_file():
        errors = []
        if log.is_file():
            errors = [line for line in log.read_text(encoding="utf-8", errors="replace").splitlines()
                      if "LogPython: Error:" in line]
        raise RuntimeError(f"Editor exited with code {returncode} without a test report. See {log}\n"
                           + "\n".join(errors[-12:]))
    try:
        result = json.loads(report.read_text(encoding="utf-8-sig"))
    except ValueError as error:
        raise RuntimeError(f"Unreadable editor test report {report}: {error}") from error
    if not isinstance(result, dict):
        raise RuntimeError(f"Expected an editor test report object in {report}")
    if returncode or result.get("status") != "passed":
        raise RuntimeError(f"Editor tests failed (exit {returncode}). See {report}\n"
                           f"{result.get('output', '')}")
    checks = result.get("checks")
    if (not isinstance(checks, list) or not checks
            or not all(isinstance(name, str) and name.strip() for name in checks)):
        raise RuntimeError(f"Expected a nonempty list of completed test names in {report}")


def run_editor_tests(name: str, *, engine_root: Path | None = None, output_root: Path | None = None,
                     project_file: Path | None = None) -> dict:

    engine = ToolPaths.load().require("engine_root", override=engine_root)
    mod = REPO / "mods" / name
    root = _target(mod, output_root or REPO / "Tmp" / name / f"test-{uuid4().hex}")
    workspace = REPO / "Tmp/BlueprintText" / f"{name}-test-{uuid4().hex}"
    with engine_slot(f"Test {name}"):
        root.mkdir(parents=True, exist_ok=False)
        try:
            project = copy_project(mod, root / "Project", project_file=project_file)
            tests = project.parent / "Tests"
            if not any(tests.glob("test_*.py")):
                raise FileNotFoundError(f"No editor tests in {tests}")
            _prepare_test_reader(project)
            script = Path(__file__).with_name("_run_editor_tests.py")
            prepared = prepare_blueprints(project, engine, workspace)
            (root / "prepare.json").write_text(json.dumps(prepared, indent=2), encoding="utf-8")
            report = root / "editor-validation.json"
            args = [current_host().editor(engine, commandlet=False), project,
                    f"-ExecutePythonScript={script}", "-unattended", "-nop4", "-nosplash",
                    "-nullrhi", "-RenderOffscreen", "-ddc=NoZenLocalFallback", f"-abslog={root / 'editor.log'}"]
            with (root / "test-console.log").open("xb") as log:
                result = subprocess.run(args, stdout=log, stderr=subprocess.STDOUT)
            _check_editor_report(report, result.returncode)
            _check_path(REPO, project.parent)
            _check_tree(project.parent)
            shutil.rmtree(project.parent)
            return dict(status="passed", reportPath=str(report), evidence=str(root), bptWorkspace=str(workspace))
        except BaseException as error:
            error.add_note(f"Test evidence: {root}. Blueprint workspace: {workspace}")
            raise
