"""Content-plugin descriptors and their mounted asset registries."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
import re
import shutil
import subprocess

from tools.UnrealEditorSupport.host import current_host

from .container import create_pak
from .native import write
from .project import CookedProject


def registry_packages(cook: CookedProject, registry: Path) -> set[str]:
    """Read the selected binary before mounting it as a plugin registry."""
    dump = cook.run.scratch / "registry-dump"
    with (cook.run.output / "registry-dump.log").open("xb") as log:
        subprocess.run([current_host().editor(cook.engine), cook.project,
                        "-run=DumpAssetRegistry", f"-Path={registry}", f"-OutDir={dump}",
                        "-PackageName", "-Tag", "-unattended", "-nop4", "-nullrhi"],
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    names = set()
    for file in dump.glob("*.txt"):
        raw = file.read_bytes()
        data = raw.decode("utf-16" if raw.startswith(b"\xff\xfe") else "utf-8-sig")
        names.update(re.findall(r"^\s*(/[^\s]+) : \d+ item\(s\)", data, re.MULTILINE))
    return names


@dataclass(frozen=True)
class ContentPlugin:
    name: str
    registry: Callable[[CookedProject], Path] | None = None

    def __post_init__(self):
        if not re.fullmatch(r"[A-Za-z0-9_]+", self.name):
            raise ValueError(f"Invalid plugin name: {self.name!r}")

    def _stage_descriptor(self, run):
        descriptor = run.output / (self.name + ".uplugin")
        template = run.mod / "Build" / descriptor.name
        if template.is_file():
            shutil.copyfile(template, descriptor)
            return
        write(descriptor, dict(FileVersion=3, Version=int(run.version[1:]),
                               VersionName=run.version[1:], FriendlyName=self.name,
                               Category="Content", CanContainContent=True,
                               EnabledByDefault=True, ExplicitlyLoaded=False, Modules=[]))

    def stage(self, cook: CookedProject, container: Path):
        registry = self.registry(cook) if self.registry is not None else cook.registry
        if not registry.is_file() or not registry.stat().st_size:
            raise ValueError(f"Missing plugin registry: {registry}")
        names = registry_packages(cook, registry)
        selected = set(cook.packages)
        if not names or names - selected or self.registry is None and names != selected:
            raise ValueError(f"Plugin registry package set differs from selection: {names ^ selected}")
        root = cook.run.scratch / "registry-pak"
        mount = f"../../../Voyage/Mods/{self.name}/AssetRegistry.bin"
        result = create_pak([(registry, mount)], root, engine=cook.engine)
        pak = Path(result["pakPath"])
        pak.replace(container.with_suffix(".pak"))

        self._stage_descriptor(cook.run)
        return dict(name=self.name, registryMount=mount, registryPackages=sorted(names))
