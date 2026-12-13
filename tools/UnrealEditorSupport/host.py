"""Native editor tools and modules. The game's cook target is a separate choice."""

from enum import Enum
import json
from pathlib import Path
import sys


class EditorHost(Enum):
    WINDOWS = "Win64"
    LINUX = "Linux"

    @property
    def binaries(self) -> Path:
        return Path("Binaries", self.value)

    @property
    def library_suffix(self) -> str:
        return ".dll" if self is EditorHost.WINDOWS else ".so"

    def editor(self, engine: Path, *, commandlet=True) -> Path:
        name = "UnrealEditor"
        if self is EditorHost.WINDOWS:
            name += "-Cmd.exe" if commandlet else ".exe"
        return engine / "Engine" / self.binaries / name

    def unreal_pak(self, engine: Path) -> Path:
        name = "UnrealPak.exe" if self is EditorHost.WINDOWS else "UnrealPak"
        return engine / "Engine" / self.binaries / name

    def module(self, name: str) -> str:
        prefix = "" if self is EditorHost.WINDOWS else "lib"
        return f"{prefix}UnrealEditor-{name}{self.library_suffix}"

    def _command(self, engine: Path, windows: str, linux: str, *args):
        scripts = engine / "Engine/Build/BatchFiles"
        if self is EditorHost.LINUX:
            return ["bash", scripts / linux, *args]
        script = scripts / windows
        if any(c in str(arg) for arg in (script, *args) for c in '&|<>^%!"\r\n'):
            raise ValueError("Unsupported command-shell characters in build path")
        return ["cmd.exe", "/d", "/c", script, *args]

    def build_plugin(self, engine: Path, plugin: Path, output: Path):
        return self._command(engine, "RunUAT.bat", "RunUAT.sh", "BuildPlugin",
                             f"-Plugin={plugin}", f"-Package={output}", "-NoTargetPlatforms",
                             "-NoP4", "-UTF8Output")

    def build_editor(self, engine: Path, target: str, project: Path):
        return self._command(engine, "Build.bat", "RunUBT.sh", target, self.value, "Development",
                             f"-Project={project}", "-WaitMutex", "-NoHotReloadFromIDE")

    def require_cook_target(self, engine: Path, target: str):
        """A modular editor can load its own plugins yet lack a requested cook platform."""
        folder = engine / "Engine" / self.binaries
        manifest = folder / "UnrealEditor.modules"
        if not self.editor(engine).is_file() or not manifest.is_file():
            raise FileNotFoundError(f"Missing {self.value} Unreal Editor or module manifest in {folder}")
        modules = json.loads(manifest.read_text(encoding="utf-8-sig"))["Modules"]
        for suffix in ("TargetPlatform", "TargetPlatformControls", "TargetPlatformSettings"):
            name = target + suffix
            if not modules.get(name) or not (folder / modules[name]).is_file():
                raise RuntimeError(f"{self.value} Unreal Editor cannot cook for {target}: missing {name} in {folder}")


def current_host() -> EditorHost:
    if sys.platform == "win32":
        return EditorHost.WINDOWS
    if sys.platform == "linux":
        return EditorHost.LINUX
    raise RuntimeError(f"Unreal editor support requires Windows or Linux, found {sys.platform}")
