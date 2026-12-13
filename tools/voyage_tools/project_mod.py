"""Cook and release a maintained Unreal project using its owned asset metadata."""

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import shutil
import subprocess
from uuid import uuid4

from tools.unreal_coordination import engine_slot
from tools.UnrealEditorSupport.host import current_host

from .archive import Layout
from .assets import virtual_path
from .build import BuildOptions, BuildRun, _check_path
from .container import pack
from .game import Game
from .installation import InstallOptions, ValidatedRelease
from .native import read, write
from .paths import REPO
from .plugin import ContentPlugin
from .project import COOK_TARGET, CookedProject, copy_project, run_editor_tests
from .toolchain import require_build_tools
from .release import Candidate, package_release
from .settings import IniSettings, ini_source, stage_ini
from .stock_build import StockEdits, StockMod
from .project_stock import ProjectStock


def project_packages(content, rows, *, allow_empty=False):
    sources = {"/Game/" + path.relative_to(content).with_suffix("").as_posix()
               for path in content.rglob("*") if path.suffix.lower() in (".umap", ".uasset")}
    missing = sources - rows.keys()
    if missing:
        raise ValueError(f"Project packages missing from the Unreal catalog: {sorted(missing)}")
    result = []
    for package in sorted(sources):
        role = rows[package]["role"]
        if role == "stub":
            continue
        if role != "unclassified":
            raise ValueError(f"Unknown role for {package}: {role}")
        virtual_path(package)
        if not (content / (package[6:] + ".uasset")).is_file():
            raise ValueError(f"Only .uasset packages are supported by the container pipeline: {package}")
        result.append(package)
    if not result and not allow_empty:
        raise ValueError("The project contains no release assets")
    return result


def cook_assets(run, project, engine, packages, tagged):
    from tools.UnrealEditorSupport.project_support import prepare_provider

    work = project.parent.parent
    prepare_provider(project, engine, work / "cook-support",
                     REPO / "tools/UnrealCookSupport/UnrealCookSupport.uplugin")
    for kind, group in (("unversioned", [p for p in packages if p not in tagged]), ("tagged", tagged)):
        if group:
            _cook_group(run, project, engine, work, group, kind)


def _cook_flags(kind):
    flags = ["-RunAsCookCommandlet", f"-targetplatform={COOK_TARGET}", "-SkipZenStore", "-CookSinglePackageNoRefs"]
    if kind == "unversioned":
        flags.append("-unversioned")
    return flags


def _cook_group(run, project, engine, work, packages, kind):
    manifest = work / f"{kind}.txt"
    manifest.write_text("\n".join(packages) + "\n", encoding="utf-8")
    log = work / f"{kind}.log"
    args = [current_host().editor(engine), project,
            "-run=CookVoyagePackages", f"-PackageManifest={manifest}", *_cook_flags(kind),
            "-unattended", "-nop4", "-nosplash", "-nullrhi", "-ddc=NoZenLocalFallback",
            f"-abslog={log}"]
    with (work / f"{kind}-console.log").open("xb") as console:
        result = subprocess.run(args, stdout=console, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f"Cook failed: {log}")
    _stage_cooked(run, project, packages, log)


def _stage_cooked(run, project, packages, log):
    if re.search(
            r"Log(Blueprint|Linker|Cook): Error:|LogStaticMesh: Error: Bad MeshDescription|"
            r"VerifyImport: Failed to find script package", log.read_text(encoding="utf-8-sig"), re.I):
        raise RuntimeError(f"Cook failed: {log}")
    for package in packages:
        for ext in (".uasset", ".uexp", ".ubulk", ".uptnl", ".m.ubulk"):
            relative = package[6:] + ext
            source = project.parent / "Saved/Cooked" / COOK_TARGET / "Voyage/Content" / relative
            if ext not in (".uasset", ".uexp") and not source.exists():
                continue
            target = run.stage / "Voyage/Content" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


@dataclass(frozen=True)
class ProjectMod:
    name: str | Path
    ini_schema: str | None = None
    ini: str | Path | None = None
    tagged: bool | tuple[str, ...] = False
    plugin: ContentPlugin | None = None
    prepare_cooked: Callable[[CookedProject], None] | None = None
    layout: Layout = field(init=False)
    project_file: Path | None = field(init=False, default=None)
    logic = False
    needs_engine = True

    def __post_init__(self):
        if Path(self.name).suffix == ".uproject":
            project = Path(self.name).absolute()
            _check_path(REPO / "mods", project)
            if project.name != "Voyage.uproject" or not project.is_file() or ".." in project.parts:
                raise ValueError(f"Expected a maintained Voyage.uproject: {project}")
            object.__setattr__(self, "project_file", project)
            object.__setattr__(self, "name", project.relative_to(REPO / "mods").parts[0])
        if self.plugin is None:
            object.__setattr__(self, "plugin", self._default_plugin())
        object.__setattr__(self, "ini", ini_source(self.ini, self.ini_schema))
        object.__setattr__(self, "layout", Layout(
            self.name, self.logic, self.ini is not None,
            self.plugin.name if self.plugin else None))
        if self.ini_schema is not None:
            IniSettings(self.mod, self.ini_schema, self.ini)
        if not isinstance(self.tagged, (bool, tuple)):
            raise ValueError("Expected a serialization selection")
        if isinstance(self.tagged, tuple):
            for package in self.tagged:
                virtual_path(self._tagged_path(package))
            if len(set(self.tagged)) != len(self.tagged):
                raise ValueError("Duplicate tagged packages")

    def _tagged_path(self, package):
        return package if package.startswith("/Game/") else f"/Game/Mods/{self.name}/{package}"

    def _default_plugin(self):
        return None

    def _tagged_packages(self, packages):
        if isinstance(self.tagged, bool):
            return packages if self.tagged else []
        tagged = [self._tagged_path(package) for package in self.tagged]
        if len(set(tagged)) != len(tagged) or not set(tagged) <= set(packages):
            raise ValueError(f"Tagged serialization selects duplicate or non-release packages: {tagged}")
        return tagged

    @property
    def mod(self):
        return REPO / "mods" / self.name

    @property
    def settings(self):
        return IniSettings(self.mod, self.ini_schema, self.ini) if self.ini_schema is not None else None

    def copy_project(self, destination: Path):
        if self.project_file is None:
            raise ValueError("Building a maintained project requires an explicit .uproject path")
        return copy_project(self.mod, destination, project_file=self.project_file)

    def run_editor_tests(self, *, engine_root=None, output_root=None):
        if self.project_file is None:
            raise ValueError("Editor tests require an explicit .uproject path")
        return run_editor_tests(self.name, engine_root=engine_root, output_root=output_root,
                                project_file=self.project_file)

    def _prepare_stock(self, run, game):
        return None

    def _verify_entry(self, run, game, container, packages):
        return {}

    def _project_inputs(self, run, engine, game, refresh_blueprints):
        from tools.BlueprintText.blueprint_workspace import Workspace, project_operation

        project = self.copy_project(run.scratch / "cook/Project")
        workspace = Workspace(REPO / "Tmp/BlueprintText" / f"{self.name}-cook-{uuid4().hex}", engine)
        with project_operation(project):
            workspace.prepare(project)
            return project, workspace.preview_catalog([]), None

    @contextmanager
    def _prepare(self, options, *, refresh_blueprints=False):
        require_build_tools()
        paths = options.load_paths(needs_engine=True)
        engine = paths.require("engine_root", override=options.engine_root)
        current_host().require_cook_target(engine, COOK_TARGET)
        with engine_slot(f"Build {self.name}"), BuildRun.create(
                self.mod, output_root=options.output_root) as run:
            game = Game.open(paths, game_root=options.game_root)
            check = game.check_version(self.mod, ignore_pinned_game_version=options.ignore_pinned_game_version)
            project, rows, cook_log = self._project_inputs(run, engine, game, refresh_blueprints)
            stock = self._prepare_stock(run, game)
            packages = project_packages(project.parent / "Content", rows, allow_empty=bool(stock))
            stock_packages = list(stock.expected) if stock else []
            if {p.casefold() for p in packages} & {p.casefold() for p in stock_packages}:
                raise ValueError("A stock destination is also an authored project package")
            tagged = self._tagged_packages(packages)
            if cook_log:
                _stage_cooked(run, project, packages, cook_log)
            elif packages:
                cook_assets(run, project, engine, packages, tagged)
            packages = packages + stock_packages
            cook = CookedProject(run, project, engine, tuple(packages))
            if self.prepare_cooked is not None:
                self.prepare_cooked(cook)
            validation, container = pack(run, game, packages, layout=self.layout,
                                         script_objects=bool(tagged) or bool(stock and stock.script_objects))
            validation.update(packages=packages, taggedPackages=tagged)
            validation.update(self._verify_entry(run, game, container, packages))
            if self.plugin:
                validation["contentPlugin"] = self.plugin.stage(cook, container)
            stage_ini(run, self.layout, self.ini, self.ini_schema, validation)
            if stock:
                validation.update(stock.verify(container))
                stock.accept()
            yield run, game, check, validation, stock.changes if stock else []

    def validate_release(self, options: InstallOptions) -> ValidatedRelease:
        return ValidatedRelease(self.layout, options)

    def build(self, options: BuildOptions = BuildOptions()) -> Candidate:
        return self._build(options)

    def _build(self, options, *, refresh_blueprints=False):
        with self._prepare(options, refresh_blueprints=refresh_blueprints) as (run, game, check, validation, changes):
            return package_release(run, game, check, changes, producer=options.producer,
                                   allow_dirty_source=options.allow_dirty_source,
                                   validation=validation, layout=self.layout)

    def verify(self, options: BuildOptions = BuildOptions()) -> dict:
        with self._prepare(options) as (run, game, _, validation, _):
            report = run.output / ("dml-verification.json" if self.logic else "project-verification.json")
            result = dict(validation, steamBuildId=game.steam_build_id, runtime="pending")
            report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return dict(result, verificationReportPath=str(report))


@dataclass(frozen=True)
class PatchMod(ProjectMod, StockEdits):
    """Build a patch from a maintained project or from edits to stock assets."""
    _overrides: dict = field(default_factory=dict, init=False, repr=False, compare=False)
    _imports: dict = field(default_factory=dict, init=False, repr=False, compare=False)

    def import_blueprint(self, package: str):
        """Declare edits for initial import and game updates only."""
        from .properties import AssetOverride

        virtual_path(package)
        if self.project_file is None or package.casefold() in {p.casefold() for p in self._imports}:
            raise ValueError(f"Expected a distinct Blueprint in a maintained project: {package}")
        self._imports[package] = AssetOverride(package)
        return self._imports[package]

    def refresh_blueprints(self, options: BuildOptions = BuildOptions()):
        """Accept missing or outdated editor inputs before taking the release copy."""
        from .blueprint_import import refresh

        return refresh(self, self._imports, options)

    def build(self, options: BuildOptions = BuildOptions(), *, refresh_blueprints=False) -> Candidate:
        """Optionally accept missing or outdated imports before cooking the saved project."""
        if refresh_blueprints and not self._imports:
            raise ValueError("Declare imported Blueprints before requesting refresh")
        return self._build(options, refresh_blueprints=refresh_blueprints)

    def _project_inputs(self, run, engine, game, refresh_blueprints):
        if not self._imports:
            return super()._project_inputs(run, engine, game, refresh_blueprints)
        from .blueprint_import import _NativeRefresh, pending, refresh_inputs, refresh_workspace

        for phase in ("cook", "after-refresh"):
            work = run.scratch / phase
            project = copy_project(self.mod, work / "Project", project_file=self.project_file,
                                   empty_content=not (self.project_file.parent / "Content").exists())
            native = _NativeRefresh.pending(project, game.steam_build_id, self._imports)
            rows = None
            if not native:
                rows, log = self._inspect_and_cook(project, engine, game, work)
                needed = pending(rows, game.steam_build_id, self._imports)
                if not needed:
                    return project, rows, log
            if not refresh_blueprints or phase == "after-refresh":
                if native:
                    raise ValueError("Missing or outdated native Blueprint declarations")
                raise ValueError(f"Missing or outdated Blueprint inputs: {sorted(needed)}")
            with refresh_workspace(self) as update:
                refresh_inputs(self, project, engine, game, self._imports, update, native=native, rows=rows)

    def _inspect_and_cook(self, project, engine, game, work):
        from tools.UnrealEditorSupport.project_support import run_in_fresh_project
        from .blueprint_import import catalog, source_packages

        # Mixed serialization needs separate cooker processes with different flags.
        if not isinstance(self.tagged, bool):
            return catalog(project, engine, work), None
        packages = source_packages(project)
        if not packages:
            return {}, None
        write(project.parent / "import.json", dict(step="cook", packages=packages,
              steamBuildId=game.steam_build_id, imports=list(self._imports)))
        output = work / "support"
        run_in_fresh_project(project, engine, output, [REPO / "tools/UnrealCookSupport/UnrealCookSupport.uplugin"],
                             Path(__file__).with_name("_import_blueprints.py"),
                             _cook_flags("tagged" if self.tagged else "unversioned"))
        if (project.parent / "completed.txt").read_text(encoding="utf-8") != "cook":
            raise RuntimeError(f"Incomplete project inspection: {output}")
        return read(project.parent / "catalog.json"), output / "load-unreal.log"

    def _prepare_stock(self, run, game):
        if self._overrides:
            return ProjectStock(run, game, self.project_file, self._overrides.values())

    def _verify_entry(self, run, game, container, packages):
        if not self._imports:
            return {}
        return dict(importedBlueprints=sorted(self._imports))

    @staticmethod
    def from_stock(name: str, *, ini: str | Path | None = None, ini_schema: str | None = None) -> StockMod:
        """Select game assets through the recipe's override and relocate operations."""
        return StockMod(name, ini=ini, ini_schema=ini_schema)


@dataclass(frozen=True)
class UPluginMod(ProjectMod):
    """A standalone content plugin installed in Paks with its own asset registry."""
    tagged: bool | tuple[str, ...] = True

    def _default_plugin(self):
        return ContentPlugin(self.name + "Catalogue")
