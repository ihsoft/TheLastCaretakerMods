"""Generate a tagged Blueprint child in an isolated source-only Unreal project."""

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import shutil
import subprocess

from .build import BuildRun
from .paths import REPO
from .relocation import Relocation


@dataclass(frozen=True)
class BlueprintChild:
    parent: Relocation
    generator: str | None
    functions: tuple[str, ...]
    defaults: dict = field(default_factory=dict)
    project: Path | None = None

    def __post_init__(self):
        if self.generator is not None and not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", self.generator):
            raise ValueError(f"Expected a commandlet name: {self.generator}")
        if isinstance(self.functions, str) or not all(isinstance(f, str) and f for f in self.functions):
            raise ValueError("Expected a sequence of function names")

    def cook(self, run: BuildRun, engine_root: Path, index: int) -> None:
        # Mirror relative include paths without bringing in old Content or build output.
        if not self.project or not self.generator:
            raise ValueError("Generating a Blueprint requires an explicit generator project")
        origin = self.project.resolve(strict=True)
        if origin.name != "Voyage.uproject" or not origin.is_relative_to(run.mod):
            raise ValueError(f"Expected a mod-owned generator project: {origin}")
        root = run.scratch / f"ue{index}"
        project = root / "mods" / run.mod.name / "Voyage.uproject"
        project.parent.mkdir(parents=True)
        shutil.copyfile(origin, project)
        shutil.copytree(origin.parent / "Source", project.parent / "Source")
        common = Path("tools/UnrealEditorGeneratorCommon/Public")
        shutil.copytree(REPO / common, root / common)
        engine = engine_root / "Engine"
        editor = engine / "Binaries/Win64/UnrealEditor-Cmd.exe"
        env = dict(os.environ, **{"UE-LocalDataCachePath": str(root / "ddc")})

        def invoke(name, *args):
            log = root / f"{name}.log"
            with log.open("xb") as stream:
                result = subprocess.run(args, cwd=project.parent, env=env,
                                        stdout=stream, stderr=subprocess.STDOUT)
            if result.returncode:
                raise RuntimeError(f"{name} failed ({result.returncode}): {log}")

        invoke("build", engine / "Build/BatchFiles/Build.bat", "VoyageEditor", "Win64",
               "Development", project, "-WaitMutex", "-NoHotReloadFromIDE")
        flags = ("-unattended", "-nop4", "-nosplash", "-nullrhi")
        package = self.parent.source
        invoke("generate", editor, project, f"-run={self.generator}",
               f"-ParentPackage={self.parent.destination}", f"-ChildPackage={package}",
               *flags, f"-abslog={root / 'generate-unreal.log'}")
        invoke("cook", editor, project, "-run=cook", "-targetplatform=Windows", "-SkipZenStore",
               "-CookSinglePackageNoRefs", f"-Package={package}", *flags,
               f"-abslog={root / 'cook-unreal.log'}")
        # Only the child ships. The editor's parent is a compilation placeholder.
        stem = Path("Voyage/Content", package.removeprefix("/Game/"))
        for ext in (".uasset", ".uexp"):
            path = stem.with_suffix(ext)
            source = project.parent / "Saved/Cooked/Windows" / path
            with source.open("rb") as src, (run.stage / path).open("xb") as dst:
                shutil.copyfileobj(src, dst)

    def verify(self, objects: list[dict], parent_objects: list[dict]) -> dict:
        package = self.parent.source
        name = self.parent.name + "_C"
        base = self.parent.new_name + "_C"

        def one(kind, export):
            matches = [o for o in objects if o["Type"] == kind and o["Name"] == export]
            if len(matches) != 1:
                raise ValueError(f"Expected one {kind} {export} in {package}")
            return matches[0]

        def check_ref(ref, kind, export):
            indices = [i for i, o in enumerate(parent_objects)
                       if o["Type"] == kind and o["Name"] == export]
            if (len(indices) != 1 or not ref or ref.get("ObjectName") != f"{kind}'{export}'"
                    or ref.get("ObjectPath") != f"{self.parent.destination}.{indices[0]}"):
                raise ValueError(f"Expected {package} to reference {self.parent.destination}.{export}")

        child = one("BlueprintGeneratedClass", name)
        cdo = one(name, "Default__" + name)
        check_ref(child.get("Super"), "BlueprintGeneratedClass", base)
        check_ref(cdo.get("Template"), base, "Default__" + base)
        if cdo.get("Class") != f"BlueprintGeneratedClass'{package}.{name}'":
            raise ValueError(f"Wrong child CDO class in {package}")
        properties = cdo.get("Properties", {})
        for key, expected in self.defaults.items():
            if key not in properties or properties[key] != expected:
                raise ValueError(f"Expected child default {package}.{key} = {expected!r}")
        extra = properties.keys() - {"UberGraphFrame", "RootComponent"} - self.defaults.keys()
        if extra:
            raise ValueError(f"Unexpected child defaults in {package}: {sorted(extra)}")
        for obj in objects:
            if obj["Type"] == "SimpleConstructionScript" and obj.get("Properties", {}).get("RootNodes"):
                raise ValueError(f"Unexpected child construction roots in {package}")
        for function in self.functions:
            one("Function", function)
        return dict(package=package, parent=self.parent.destination, generator=self.generator,
                    superClass=child["Super"], template=cdo["Template"], functions=list(self.functions),
                    defaults={key: properties[key] for key in self.defaults})
