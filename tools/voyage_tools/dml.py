"""Additive DML actors built from a maintained Voyage project."""

from contextlib import contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import ClassVar
from uuid import uuid4

from tools.unreal_coordination import engine_slot

from .archive import Layout
from .build import BuildOptions, BuildRun
from .container import pack, reopen
from .game import Game
from .installation import InstallOptions, ValidatedRelease
from .paths import REPO, ToolPaths
from .project import copy_project, prepare_blueprints, run_editor_tests
from .release import Candidate, package_release
from .settings import IniSettings, logic_ini_path


@dataclass(frozen=True)
class DmlMod:
    name: str
    assets: tuple[str, ...] = ()
    ini_schema: str | None = None
    tagged: tuple[str, ...] = ()
    needs_engine: ClassVar[bool] = True

    def __post_init__(self):
        if not re.fullmatch(r"[A-Za-z0-9_]+", self.name):
            raise ValueError(f"Invalid DML identity: {self.name}")
        if isinstance(self.assets, str) or isinstance(self.tagged, str):
            raise ValueError("Expected sequences of relative DML asset names")
        names = self._names
        if (any(not re.fullmatch(r"[A-Za-z0-9_]+(?:/[A-Za-z0-9_]+)*", n) for n in names)
                or len(set(map(str.casefold, names))) != len(names)):
            raise ValueError(f"Expected unique relative DML assets including implicit ModActor: {names}")
        if len(set(self.tagged)) != len(self.tagged) or not set(self.tagged) <= set(names):
            raise ValueError("Tagged assets must be a unique subset of the DML packages")

    @property
    def settings(self) -> IniSettings | None:
        if self.ini_schema is None:
            return None
        return IniSettings(REPO / "mods" / self.name, self.ini_schema)

    @property
    def _names(self) -> tuple[str, ...]:
        names = ("ModActor", *self.assets)
        settings = self.settings
        return (*names, settings.parser) if settings else names

    def _package(self, name: str) -> str:
        return f"/Game/Mods/{self.name}/{name}"

    @property
    def packages(self) -> list[str]:
        return [self._package(n) for n in self._names]

    @property
    def entry_class(self) -> str:
        return self._package("ModActor") + ".ModActor_C"

    def _check_actor(self, objects: list[dict]) -> None:
        entry = self._package("ModActor")
        classes = [o for o in objects if o.get("Name") == "ModActor_C"]
        defaults = [(i, o) for i, o in enumerate(objects) if o.get("Name") == "Default__ModActor_C"]
        if len(classes) != 1 or len(defaults) != 1:
            raise ValueError(f"Expected one DML entry class and default object in {entry}")
        actor = classes[0]
        index, cdo = defaults[0]
        if (actor.get("Type") != "BlueprintGeneratedClass" or actor.get("Package") != entry
                or actor.get("bCooked") is not True or "CLASS_Abstract" in actor.get("ClassFlags", "")
                or actor.get("SuperStruct") != dict(ObjectName="Class'Actor'", ObjectPath="/Script/Engine")
                or actor.get("ClassDefaultObject", {}).get("ObjectPath") != f"{entry}.{index}"
                or cdo.get("Package") != entry or cdo.get("Type") != "ModActor_C"
                or cdo.get("Class") != f"BlueprintGeneratedClass'{self.entry_class}'"
                or "RF_ClassDefaultObject" not in cdo.get("Flags", "")):
            raise ValueError(f"Invalid cooked DML actor: {self.entry_class}")

    def _cook(self, run: BuildRun, game: Game, engine: Path) -> dict:
        work = run.scratch / "cook"
        project = copy_project(run.mod, work / "Project")
        from tools.UnrealEditorSupport.project_support import prepare_provider

        workspace = REPO / "Tmp/BlueprintText" / f"{self.name}-cook-{uuid4().hex}"
        prepare_blueprints(project, engine, workspace)
        prepare_provider(project, engine, work / "cook-support",
                         REPO / "tools/UnrealCookSupport/UnrealCookSupport.uplugin")
        tagged = [self._package(n) for n in self.tagged]
        groups = [("unversioned", [p for p in self.packages if p not in tagged]), ("tagged", tagged)]
        for kind, packages in groups:
            if not packages:
                continue
            manifest = work / f"{kind}.txt"
            manifest.write_text("\n".join(packages) + "\n", encoding="utf-8")
            log = work / f"{kind}.log"
            args = [engine / "Engine/Binaries/Win64/UnrealEditor-Cmd.exe", project,
                    "-run=CookVoyagePackages", "-RunAsCookCommandlet", f"-PackageManifest={manifest}",
                    "-targetplatform=Windows", "-SkipZenStore", "-CookSinglePackageNoRefs",
                    "-unattended", "-nop4", "-nosplash", "-nullrhi", "-ddc=NoZenLocalFallback",
                    f"-abslog={log}"]
            if kind == "unversioned":
                args.append("-unversioned")
            with (work / f"{kind}-console.log").open("xb") as console:
                result = subprocess.run(args, stdout=console, stderr=subprocess.STDOUT)
            if result.returncode or re.search(
                    r"Log(Blueprint|Linker|Cook): Error:|LogStaticMesh: Error: Bad MeshDescription|"
                    r"VerifyImport: Failed to find script package", log.read_text(encoding="utf-8-sig"), re.I):
                raise RuntimeError(f"Cook failed: {log}")
            # A second cook can clear Saved/Cooked.
            for package in packages:
                for ext in (".uasset", ".uexp", ".ubulk", ".uptnl", ".m.ubulk"):
                    relative = package[6:] + ext
                    source = project.parent / "Saved/Cooked/Windows/Voyage/Content" / relative
                    if ext not in (".uasset", ".uexp") and not source.exists():
                        continue
                    target = run.stage / "Voyage/Content" / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(source, target)
        validation, container = pack(run, game, self.packages, logic_mods=True, script_objects=bool(tagged))
        self._check_actor(reopen(run, game, container, self._package("ModActor")))
        return dict(validation, entryClass=self.entry_class, packages=self.packages, taggedPackages=tagged)

    @contextmanager
    def _prepare(self, options: BuildOptions):
        paths = ToolPaths.load()
        mod = paths.repo / "mods" / self.name
        game = Game.open(paths, game_root=options.game_root)
        check = game.check_version(mod, ignore_pinned_game_version=options.ignore_pinned_game_version)
        engine = paths.require("engine_root", override=options.engine_root)
        inputs = self.settings
        if inputs:
            inputs.check_inputs()
        with engine_slot(f"Build {self.name}"), BuildRun.create(
            mod, repo=paths.repo, output_root=options.output_root
        ) as run:
            validation = self._cook(run, game, engine)
            settings = None
            if inputs:
                settings = run.output / inputs.ini.name
                shutil.copyfile(inputs.ini, settings)
                validation["runtimeIni"] = logic_ini_path(settings.name)
                validation["settingsSchema"] = inputs.schema.relative_to(mod).as_posix()
            yield run, game, check, validation, settings

    def validate_release(self, options: InstallOptions) -> ValidatedRelease:
        layout = Layout(self.name, logic=True, settings=self.settings is not None)
        return ValidatedRelease(layout, options)

    def copy_project(self, destination: Path) -> Path:
        return copy_project(REPO / "mods" / self.name, destination)

    def run_editor_tests(self, *, engine_root=None, output_root=None) -> dict:
        return run_editor_tests(self.name, engine_root=engine_root, output_root=output_root)

    def build(self, options: BuildOptions = BuildOptions()) -> Candidate:
        """Cook the declared DML project, verify ModActor and package the candidate with its optional INI."""
        with self._prepare(options) as (run, game, check, validation, settings):
            return package_release(run, game, check, [], producer=options.producer,
                                   allow_dirty_source=options.allow_dirty_source,
                                   validation=validation, logic_mods=True, runtime_ini=settings)

    def verify(self, options: BuildOptions = BuildOptions()) -> dict:
        with self._prepare(options) as (run, game, _, validation, _):
            report = run.output / "dml-verification.json"
            result = dict(validation, steamBuildId=game.steam_build_id, runtime="pending")
            report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return dict(result, verificationReportPath=str(report))
