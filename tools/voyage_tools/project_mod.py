"""Cook and release a maintained Unreal project using its owned asset metadata."""

from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
import json
from pathlib import Path
import re
import shutil
import subprocess

from tools.coordination.unreal import engine_slot
from tools.UnrealEditorSupport.host import current_host

from .archive import Layout
from .assets import virtual_path
from .build import BuildOptions, BuildRun, _check_path
from .container import pack
from .cooked_parent import CookedParent
from .game import Game
from .installation import InstallOptions, ValidatedRelease
from .data_import import DataAssetEdits, pending_data_assets, verify_data_assets
from .mesh_import import MeshRecipeContext, MeshSource, pending_meshes
from .project_import import ProjectDeclarations, ProjectUpdate, generate
from .native import read, write
from .paths import REPO
from .plugin import ContentPlugin
from .project import COOK_TARGET, CookedProject, cook_metadata, copy_project, run_editor_tests
from .toolchain import require_build_tools
from .release import Candidate, package_release
from .settings import IniSettings, ini_source, stage_ini
from .stock_build import StockEdits, StockMod
from .static_mesh import validate_meshes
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
        if role == "cookedParent" and not (content / (package[6:] + ".uexp")).is_file():
            raise ValueError(f"Missing cooked parent payload for {package}")
        if role in ("stub", "cookedParent"):
            continue
        if role != "unclassified":
            raise ValueError(f"Unknown role for {package}: {role}")
        virtual_path(package)
        world = (content / (package[6:] + ".umap")).is_file()
        if world == (content / (package[6:] + ".uasset")).is_file():
            raise ValueError(f"Expected one source package for {package}")
        if world != (rows[package].get("class") == "/Script/Engine.World"):
            raise ValueError(f"Unexpected world package type for {package}")
        result.append(package)
    if not result and not allow_empty:
        raise ValueError("The project contains no release assets")
    return result


@dataclass(frozen=True)
class CookSettings:
    """Cook options for the game's target format, independent of the host OS."""

    embed_material_shaders: bool = False
    target_d3d_shaders: bool = False

    def arguments(self) -> tuple[str, ...]:
        if type(self.embed_material_shaders) is not bool or type(self.target_d3d_shaders) is not bool:
            raise ValueError("Cook settings must be booleans")
        result = []
        if self.embed_material_shaders:
            result.append("-ini:Game:[/Script/UnrealEd.ProjectPackagingSettings]:bShareMaterialShaderCode=False")
        if self.target_d3d_shaders:
            result.append("-ini:Engine:[/Script/WindowsTargetPlatform.WindowsTargetSettings]:"
                          "D3D12TargetedShaderFormats=PCD3D_SM6,D3D11TargetedShaderFormats=PCD3D_SM5")
        return tuple(result)


def _cook_flags():
    """The editor omits native versions and keeps property tags for every project package."""
    return ["-RunAsCookCommandlet", f"-targetplatform={COOK_TARGET}", "-SkipZenStore",
            "-CookSinglePackageNoRefs", "-unversioned", "-VoyageProjectCook"]


def cook_selection(run, project, engine, packages, workspace):
    """Cook an explicit selection on a disposable copy for diagnostics, without a release."""
    from .project import prepare_blueprints

    if not packages or len({p.casefold() for p in packages}) != len(packages):
        raise ValueError("Select unique project packages")
    for package in packages:
        source = project.parent / virtual_path(package).removeprefix("Voyage/")
        if not (source.is_file() or source.with_suffix(".umap").is_file()):
            raise ValueError(f"Missing project package: {package}")
    with engine_slot("Cook selected project packages"):
        current_host().require_cook_target(engine, COOK_TARGET)
        prepared = prepare_blueprints(project, engine, workspace)
        write(run.root / "prepare.json", prepared)
        cook_assets(run, project, engine, packages)


def cook_assets(run, project, engine, packages, settings=CookSettings()):
    from tools.UnrealEditorSupport.project_support import prepare_provider

    work = project.parent.parent
    prepare_provider(project, engine, work / "cook-support",
                     REPO / "tools/UnrealCookSupport/UnrealCookSupport.uplugin")
    manifest = work / "packages.txt"
    manifest.write_text("\n".join(packages) + "\n", encoding="utf-8")
    log = work / "cook.log"
    args = [current_host().editor(engine), project,
            "-run=CookVoyagePackages", f"-PackageManifest={manifest}", *_cook_flags(),
            "-unattended", "-nop4", "-nosplash", "-nullrhi", "-ddc=NoZenLocalFallback",
            *settings.arguments(),
            f"-abslog={log}"]
    # Unreal writes its own log. A separate redirected file can stay locked by
    # an editor child process after cook, preventing import workspace cleanup.
    result = subprocess.run(args, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f"Cook exited with code {result.returncode}: {log}")
    _stage_cooked(run, project, packages, log)


def _stage_cooked(run, project, packages, log):
    if diagnostic := re.search(
            r"Log(Blueprint|Linker|Cook): Error:|LogStaticMesh: Error: Bad MeshDescription|"
            r"VerifyImport: Failed to find script package", log.read_text(encoding="utf-8-sig"), re.I):
        line = diagnostic.string[:diagnostic.start()].count("\n") + 1
        raise RuntimeError(f"Cook failed: {log}:{line}: {diagnostic.string.splitlines()[line - 1]}")
    for package in packages:
        world = (project.parent / "Content" / (package[6:] + ".umap")).is_file()
        header = ".umap" if world else ".uasset"
        for ext in (header, ".uexp", ".ubulk", ".uptnl", ".m.ubulk"):
            relative = package[6:] + ext
            source = project.parent / "Saved/Cooked" / COOK_TARGET / "Voyage/Content" / relative
            if ext not in (header, ".uexp") and not source.exists():
                continue
            target = run.stage / "Voyage/Content" / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)


@dataclass(frozen=True)
class ProjectMod:
    name: str | Path
    ini_schema: str | None = None
    ini: str | Path | None = None
    cook_settings: CookSettings = CookSettings()
    plugin: ContentPlugin | None = None
    prepare_cooked: Callable[[CookedProject], None] | None = None
    validate_packed: Callable[[CookedProject, Path], None] | None = None
    layout: Layout = field(init=False)
    project_file: Path | None = field(init=False, default=None)
    _imports: dict = field(default_factory=dict, init=False, repr=False, compare=False)
    _data_imports: dict = field(default_factory=dict, init=False, repr=False, compare=False)
    _mesh_recipes: dict = field(default_factory=dict, init=False, repr=False, compare=False)
    _mesh_requirements: dict = field(default_factory=dict, init=False, repr=False, compare=False)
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
            self.plugin.name if self.plugin else None,
            plugin_patch=self.plugin is not None and isinstance(self, PatchMod)))
        if self.ini_schema is not None:
            IniSettings(self.mod, self.ini_schema, self.ini)
        if not isinstance(self.cook_settings, CookSettings):
            raise ValueError("Expected CookSettings")
        self.cook_settings.arguments()

    def _default_plugin(self):
        return None

    def _declare_input(self, package):
        virtual_path(package)
        if self.project_file is None:
            raise ValueError("Expected a maintained project")
        inputs = self._mesh_recipes.keys() | self._imports.keys() | self._data_imports.keys()
        for edit in getattr(self, "_overrides", {}).values():
            if isinstance(edit, CookedParent):
                inputs.update((edit.package, edit.destination))
        if package.casefold() in {p.casefold() for p in inputs}:
            raise ValueError(f"Conflicting project input: {package}")

    def import_data_asset(self, package: str) -> DataAssetEdits:
        """Declare reference edits for initial import and game updates."""
        self._declare_input(package)
        self._data_imports[package] = DataAssetEdits()
        return self._data_imports[package]

    def adopt_data_assets(self, *packages, options=BuildOptions()):
        """Explicitly regenerate reviewed, unmarked project DataAssets once."""
        if not packages or set(packages) - self._data_imports.keys():
            raise ValueError("Select declared DataAssets to adopt")
        with self._prepare(options, refresh_sources=True, adopt=packages) as (_, _, _, validation, _):
            return validation

    def derive_static_mesh(self, package: str, *, recipe: Callable[[MeshRecipeContext], MeshSource]):
        """Generate an editable project mesh when missing or from an older Steam build."""
        self._declare_input(package)
        if not callable(recipe):
            raise ValueError("Expected a maintained project and a callable StaticMesh recipe")
        self._mesh_recipes[package] = recipe

    def adopt_static_meshes(self, *packages, options=BuildOptions()):
        """Explicit one-time regeneration of legacy unmarked meshes, with packed validation."""
        if not packages or set(packages) - self._mesh_recipes.keys():
            raise ValueError("Select declared StaticMesh recipes to adopt")
        with self._prepare(options, refresh_sources=True, adopt=packages) as (_, _, _, validation, _):
            return validation

    def require_static_mesh(self, package: str, *, min_nanite_triangles: int):
        """Require a complete Nanite decode of this shipped project mesh."""
        virtual_path(package)
        if type(min_nanite_triangles) is not int or min_nanite_triangles < 1:
            raise ValueError("Expected a positive integer minimum triangle count")
        if package in self._mesh_requirements:
            raise ValueError(f"Duplicate StaticMesh requirement: {package}")
        self._mesh_requirements[package] = min_nanite_triangles

    @property
    def mod(self):
        return REPO / "mods" / self.name

    @property
    def settings(self):
        return IniSettings(self.mod, self.ini_schema, self.ini) if self.ini_schema is not None else None

    def copy_project(self, destination: Path, *, game: Game | None = None):
        if self.project_file is None:
            raise ValueError("Building a maintained project requires an explicit .uproject path")
        return copy_project(self.mod, destination, project_file=self.project_file, game=game)

    def run_editor_tests(self, *, engine_root=None, output_root=None):
        if self.project_file is None:
            raise ValueError("Editor tests require an explicit .uproject path")
        return run_editor_tests(self.name, engine_root=engine_root, output_root=output_root,
                                project_file=self.project_file)

    def _prepare_stock(self, run, game):
        return None

    def _verify_entry(self, run, game, container, packages):
        return {}

    def _inspect_and_cook(self, project, engine, game, work, adopt, update, parents, *, run, refresh_templates=False):
        from tools.UnrealEditorSupport.project_support import run_in_fresh_project
        from .blueprint_import import source_packages

        packages = source_packages(project)
        content = project.parent / "Content"
        pairs = {"/Game/" + p.relative_to(content).with_suffix("").as_posix() for p in content.rglob("*.uexp")}
        if pairs != set(parents) or any(not (content / (p[6:] + ".uasset")).is_file() for p in pairs):
            raise ValueError(f"Cooked parents must match declared .uasset/.uexp pairs: {sorted(pairs)}")
        for edit in parents.values():
            if edit.package not in packages:
                raise ValueError(f"Missing project child Blueprint at {edit.package}")
        if not packages:
            return {}, None
        write(project.parent / "import.json", dict(step="cook", packages=packages,
              cookedParents=list(parents),
              preserveInstances={edit.package: edit.destination for edit in parents.values()
                                 if edit.preserve_instances},
              steamBuildId=game.steam_build_id, imports=list(self._imports),
              allowEmpty=bool(getattr(self, "_overrides", None)),
              meshes=list(self._mesh_recipes), adopt=adopt, generated=update.requests if update else {},
              dataAssets=list(self._data_imports),
              refreshTemplates=refresh_templates, itemTemplates=update.templates if update else {},
              dataHistory={p: r["history"] for p, r in update.data.items()} if update else {},
              materialStubs=update.stubs if update else {}))
        output = work / "support"
        before_load = None
        folder = f"/Game/Mods/{self.name}/Localization"
        table = f"{folder}/ST_Localize"
        library = f"{folder}/BFL_Localize"
        if table in packages or library in packages:
            from .localization import gather_table
            if table not in packages or library not in packages:
                raise ValueError(f"Expected ST_Localize and BFL_Localize in {folder}. "
                                 "See tools/voyage_tools/docs/localization.md#localize-for-blueprint-calls")

            def before_load():
                # The packager must be the first writer to run.output.
                gather_table(project, engine, run.root / "localization/Localize" / work.name, table)

        run_in_fresh_project(project, engine, output, [REPO / "tools/UnrealCookSupport/UnrealCookSupport.uplugin"],
                             Path(__file__).with_name("_import_blueprints.py"),
                             [*_cook_flags(), *self.cook_settings.arguments()], before_load=before_load)
        if (project.parent / "completed.txt").read_text(encoding="utf-8") != "cook":
            raise RuntimeError(f"Incomplete project inspection: {output}")
        return read(project.parent / "catalog.json"), output / "load-unreal.log"

    def _project_inputs(self, run, engine, game, refresh_blueprints, refresh_sources, adopt, stock, headers):
        from .blueprint_import import _NativeRefresh, pending, refresh_inputs, refresh_workspace
        update = None
        refreshed = False
        # A regenerated native module must be ready before the editor can load the project.
        for phase in ("cook", "refresh-cook", "final-cook"):
            work = run.scratch / phase
            project = copy_project(self.mod, work / "Project", project_file=self.project_file, game=game,
                                   empty_content=not (self.project_file.parent / "Content").exists(),
                                   declarations=headers)
            if stock:
                stock.stage_parents(project)
            if update:
                update.stage(project)
            native = _NativeRefresh.pending(project, game.steam_build_id, self._imports) if self._imports else None
            refresh_templates = bool(headers.items and headers.items.templates and not update)
            rows, log = (None, None) if native else self._inspect_and_cook(
                project, engine, game, work, adopt, update, stock.parents if stock else {},
                run=run, refresh_templates=refresh_templates)
            missing = pending(rows, game.steam_build_id, self._imports) if self._imports and not native else set()
            if native or missing:
                if not refresh_blueprints or refreshed or update:
                    if native:
                        raise ValueError("Missing or outdated native Blueprint declarations")
                    raise ValueError(f"Missing or outdated Blueprint inputs: {sorted(missing)}")
                with refresh_workspace(self) as workspace:
                    refresh_inputs(self, project, engine, game, self._imports, workspace, native=native, rows=rows,
                                   headers=headers)
                refreshed = True
                continue
            meshes = pending_meshes(rows, game.steam_build_id, self._mesh_recipes, adopt)
            data = pending_data_assets(rows, game.steam_build_id, self._data_imports, adopt)
            if not meshes and not data and not refresh_templates:
                if headers.items and not update:
                    # Repair editor support without overwriting a current, possibly edited item.
                    update = ProjectUpdate(project, project, headers.items)
                return project, rows, log, update
            if not refresh_sources or update:
                raise ValueError(f"Missing or outdated project inputs: {sorted(meshes | data)}")
            if data:
                headers.discover_items(self.project_file, game, self._data_imports)
            update = generate(self, project, engine, game, run.scratch / "source-refresh", meshes, data, rows,
                              stock=stock, headers=headers)
            adopt = ()
        raise RuntimeError("Project inputs are still outdated after refresh")

    @contextmanager
    def _prepare(self, options, *, refresh_blueprints=False, refresh_sources=False, adopt=()):
        require_build_tools()
        paths = options.load_paths(needs_engine=True)
        engine = paths.require("engine_root", override=options.engine_root)
        current_host().require_cook_target(engine, COOK_TARGET)
        with engine_slot(f"Build {self.name}"), BuildRun.create(
                self.mod, output_root=options.output_root) as run:
            game = Game.open(paths, game_root=options.game_root)
            check = game.check_version(self.mod, ignore_pinned_game_version=options.ignore_pinned_game_version)
            headers = ProjectDeclarations.plan(self.project_file, game, self._data_imports)
            if headers.items and not refresh_sources:
                raise ValueError("Missing or outdated item declarations")
            if headers.graph and not refresh_sources:
                raise ValueError(f"Outdated editor declarations. Run python -m tools.voyage_tools declare {self.name}")
            stock = self._prepare_stock(run, game)
            project, rows, cook_log, update = self._project_inputs(
                run, engine, game, refresh_blueprints, refresh_sources, adopt, stock, headers)
            packages = project_packages(project.parent / "Content", rows, allow_empty=bool(stock))
            if stock and any(edit.package not in packages for edit in stock.parents.values()):
                raise ValueError("Every inherited Blueprint needs an authored child in the project")
            stock_packages = [*stock.expected, *stock.parents] if stock else []
            if {p.casefold() for p in packages} & {p.casefold() for p in stock_packages}:
                raise ValueError("A stock destination is also an authored project package")
            if cook_log:
                _stage_cooked(run, project, packages, cook_log)
            cooked_packages = packages
            packages = packages + stock_packages
            cook = CookedProject(run, project, engine, tuple(packages), game)
            if self.prepare_cooked is not None:
                self.prepare_cooked(cook)
            validation, container = pack(run, game, packages, layout=self.layout, engine=engine,
                                         metadata=cook_metadata(project) if cooked_packages else None,
                                         additions=stock_packages)
            validation.update(packages=packages, taggedPackages=[p for p in cooked_packages
                                                                if p not in cook.replacements])
            if cook.replacements:
                validation["replacedPackages"] = sorted(cook.replacements)
            validation.update(validate_meshes(game, container, cooked_packages, rows, self._mesh_requirements))
            validation.update(self._verify_entry(run, game, container, packages))
            if self.validate_packed is not None:
                self.validate_packed(cook, container)
            if self._data_imports:
                validation["importedDataAssets"] = sorted(self._data_imports)
            if update:
                verify_data_assets(game, container, update.expected)
            if self.plugin:
                validation["contentPlugin"] = self.plugin.stage(cook, container)
            table_plan = project.parent / "localize.json"
            if table_plan.is_file():
                validation["localize"] = read(table_plan)["coverage"]
            stage_ini(run, self.layout, self.ini, self.ini_schema, validation)
            if stock:
                validation.update(stock.verify(container))
                if stock.updates and Game.open(game_root=game.root).steam_build_id != game.steam_build_id:
                    raise RuntimeError("Game changed during cooked parent refresh")
                stock.accept()
            if update:
                from .blueprint_import import refresh_workspace
                with refresh_workspace(self) as workspace:
                    accepted = update.accept(self, game, workspace)
                    if update.profile:
                        validation["refreshedItemDeclarations"] = update.profile.path.as_posix()
                    templates = {"Content/" + p[6:] + ".uasset" for p in update.templates}
                    if templates.intersection(accepted):
                        validation["refreshedItemTemplates"] = [p for p in accepted if p in templates]
                    data = {"Content/" + p[6:] + ".uasset" for p in update.data}
                    if data:
                        validation["refreshedDataAssets"] = [p for p in accepted if p in data]
                    if update.requests:
                        validation["refreshedMeshes"] = [p for p in accepted if p.startswith("Content/")
                                                         and p not in data and p not in templates]
            if headers.graph:
                validation["refreshedDeclarations"] = headers.graph.accept(game, run.root / "declarations")
            yield run, game, check, validation, stock.changes if stock else []

    def validate_release(self, options: InstallOptions) -> ValidatedRelease:
        return ValidatedRelease(self.layout, options)

    def build(self, options: BuildOptions = BuildOptions()) -> Candidate:
        return self._build(options)

    def build_variants(self, default: str, variants: dict[str, str | Path],
                       options: BuildOptions = BuildOptions()) -> dict[str, Candidate]:
        """Cook once, then package the default INI and each alternative separately."""
        names = [default, *variants]
        if (not self.ini or not variants or any(not isinstance(n, str)
                or not re.fullmatch(r"[A-Za-z0-9_-]+", n)
                or re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]|scratch|output", n, re.I) for n in names)
                or len(set(n.casefold() for n in names)) != len(names)):
            raise ValueError("Expected a default INI and distinct variant names")
        sources = {default: self.ini, **{n: ini_source(p, self.ini_schema) for n, p in variants.items()}}
        if None in sources.values():
            raise ValueError("Every variant requires an INI")
        results = {}
        with self._prepare(options, refresh_blueprints=True, refresh_sources=True) as prepared:
            run, game, check, validation, changes = prepared
            for name, source in sources.items():
                variant = replace(run, root=run.root / name)
                variant.output.mkdir(parents=True)
                for file in self.layout.files:
                    if not file.endswith(".ini"):
                        shutil.copyfile(run.output / file, variant.output / file)
                report = dict(validation, variant=name, iniSource=source.as_posix())
                report["container"] = str(variant.output / (self.layout.stem + ".utoc"))
                stage_ini(variant, self.layout, source, self.ini_schema, report)
                results[name] = package_release(
                    variant, game, check, changes, producer=options.producer,
                    allow_dirty_source=options.allow_dirty_source, validation=report, layout=self.layout)
        return results

    def _build(self, options, *, refresh_blueprints=False):
        with self._prepare(options, refresh_blueprints=refresh_blueprints, refresh_sources=True) as prepared:
            run, game, check, validation, changes = prepared
            return package_release(run, game, check, changes, producer=options.producer,
                                   allow_dirty_source=options.allow_dirty_source,
                                   validation=validation, layout=self.layout)

    def verify(self, options: BuildOptions = BuildOptions()) -> dict:
        with self._prepare(options) as (run, game, _, validation, _):
            report = run.output / "project-verification.json"
            result = dict(validation, steamBuildId=game.steam_build_id, runtime="pending")
            report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return dict(result, verificationReportPath=str(report))


@dataclass(frozen=True)
class PatchMod(ProjectMod, StockEdits):
    """Build a patch from a maintained project or from edits to stock assets."""
    _overrides: dict = field(default_factory=dict, init=False, repr=False, compare=False)

    def inherit(self, package: str, *, parent: str, preserve_instances: bool = False) -> None:
        """Maintain a cooked parent and optionally preserve preplaced map instances."""
        self._declare_input(package)
        self._declare_input(parent)
        self._declare(CookedParent(package, parent, preserve_instances))

    def import_blueprint(self, package: str):
        """Declare edits for initial import and game updates only."""
        from .properties import AssetEdits

        self._declare_input(package)
        self._imports[package] = AssetEdits(package)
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

    def _prepare_stock(self, run, game):
        if self._overrides:
            return ProjectStock(run, game, self.project_file, self._overrides.values())

    def _verify_entry(self, run, game, container, packages):
        if not self._imports:
            return {}
        return dict(importedBlueprints=sorted(self._imports))

    @staticmethod
    def from_stock(name: str, *, ini: str | Path | None = None, ini_schema: str | None = None) -> StockMod:
        """Build directly from selected game assets without a maintained project."""
        return StockMod(name, ini=ini, ini_schema=ini_schema)


@dataclass(frozen=True)
class UPluginMod(ProjectMod):
    """A standalone content plugin installed in Paks with its own asset registry."""

    def _default_plugin(self):
        return ContentPlugin(self.name + "Catalogue")
