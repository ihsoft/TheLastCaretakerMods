"""Native editor tools and modules. The game's cook target is a separate choice."""

from enum import Enum
import json
from pathlib import Path, PureWindowsPath
import shlex
import sys


def is_unreal_command(executable, arguments):
    """Recognize direct launches and common UE entry points on either host.

    This guards against accidental use of a generic runner, not arbitrary shell code.
    """
    def program(value):
        # Recognize both path separators even when checking another host's command.
        return PureWindowsPath(str(value).strip().strip("\"'").casefold())

    target = program(executable)
    name = target.name.removesuffix(".exe")
    args = iter(arguments)
    if name == "dotnet":
        target = program(next((a for a in args if a != "exec"), ""))
    elif name in {"cmd", "bash", "sh"}:
        if name == "cmd":
            if not any(str(arg).casefold() in {"/c", "/k"} for arg in args):
                return False
            command = next(args, "")
        else:
            command = next((arg for arg in args if not str(arg).startswith("-")), "")
        # The host passes a script path as a single argument. Also recognize a
        # quoted command string without mistaking later data arguments for tools.
        target = program(command)
        if isinstance(command, str) and not (target.root and target.suffix in {".bat", ".sh", ".exe"}):
            try:
                words = iter(shlex.split(command, posix=False))
            except ValueError:
                return False
            first = next(words, "")
            if first.casefold() in {"call", "exec"}:
                first = next(words, None) or next(args, "")
            target = program(first)
    if target.name in {"build.bat", "build.sh"}:
        return target.match("engine/build/batchfiles/*") or target.match("engine/build/batchfiles/linux/*")
    return target.name.removesuffix(".exe") in {
        "unrealeditor", "unrealeditor-cmd", "unrealpak", "unrealbuildtool", "automationtool",
        "unrealbuildtool.dll", "automationtool.dll", "runuat.bat", "runuat.sh", "runubt.sh",
    }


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

    def build_editor(self, engine: Path, target: str, project: Path, *arguments):
        return self._command(engine, "Build.bat", "RunUBT.sh", target, self.value, "Development",
                             f"-Project={project}", "-WaitMutex", "-NoHotReloadFromIDE", *arguments)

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
