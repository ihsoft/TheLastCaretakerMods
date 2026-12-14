"""Disposable copies and editor checks for maintained Voyage projects."""

from dataclasses import dataclass
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from uuid import uuid4

from tools.unreal_coordination import engine_slot
from tools.UnrealEditorSupport.host import current_host

from .build import BuildRun, _check_path, _check_tree
from .game import Game
from .primary_profile import editor_source
from .paths import REPO, ToolPaths

# Voyage ships Windows content even when a different host runs the editor.
COOK_TARGET = "Windows"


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
                 empty_content: bool = False, game: Game | None = None) -> Path:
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
    if declaration.is_file():
        support = json.loads(declaration.read_text(encoding="utf-8-sig"))
        if support.get("schema") != 1:
            raise ValueError(f"Unsupported editor support schema in {declaration}")
        for plugin in support["plugins"]:
            origin = Path(os.path.abspath(source / plugin["source"]))
            plugin["source"] = copied(origin)
            for overlay in plugin.get("overlays", []):
                overlay["source"] = copied(Path(os.path.abspath(origin.parent / overlay["source"])))
            _primary_asset_support(plugin, origin, target, game)
    if empty_content:
        (target / "Content").mkdir()
    for p in entries:
        if empty_content and p.name == "Content":
            continue
        if p == declaration:
            (target / p.name).write_text(json.dumps(support, indent=2) + "\n", encoding="utf-8")
        elif p.is_dir():
            shutil.copytree(p, target / p.name)
        else:
            shutil.copy2(p, target / p.name)
    return target / "Voyage.uproject"


def prepare_blueprints(project: Path, engine: Path, workspace: Path):
    from tools.BlueprintText.blueprint_workspace import Workspace, lock, project_operation

    bpt = Workspace(workspace, engine)
    with lock(workspace.with_name(workspace.name + ".workspace.lock")), project_operation(project):
        return bpt.prepare(project)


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
            script = project.parent / "Tests/ValidateEditor.py"
            if not script.is_file():
                raise FileNotFoundError(script)
            prepared = prepare_blueprints(project, engine, workspace)
            (root / "prepare.json").write_text(json.dumps(prepared, indent=2), encoding="utf-8")
            report = root / "editor-validation.json"
            args = [current_host().editor(engine, commandlet=False), project,
                    f"-ExecutePythonScript={script}", "-unattended", "-nop4", "-nosplash",
                    "-nullrhi", "-RenderOffscreen", "-ddc=NoZenLocalFallback", f"-abslog={root / 'editor.log'}"]
            with (root / "test-console.log").open("xb") as log:
                env = dict(os.environ, VOYAGE_EDITOR_TEST_RUN=str(root), VOYAGE_EDITOR_TEST_MOD=str(mod))
                result = subprocess.run(args, env=env, stdout=log, stderr=subprocess.STDOUT)
            if result.returncode or json.loads(report.read_text(encoding="utf-8-sig")).get("status") != "passed":
                raise RuntimeError(f"Editor tests failed: {report}")
            _check_path(REPO, project.parent)
            _check_tree(project.parent)
            shutil.rmtree(project.parent)
            return dict(status="passed", reportPath=str(report), evidence=str(root), bptWorkspace=str(workspace))
        except BaseException as error:
            error.add_note(f"Test evidence: {root}. Blueprint workspace: {workspace}")
            raise
