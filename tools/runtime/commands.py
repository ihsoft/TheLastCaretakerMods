"""Run external tools. Unreal programs belong to tools.UnrealEditorSupport.launch."""

from dataclasses import dataclass
from pathlib import Path
import sys

from tools.UnrealEditorSupport.host import is_unreal_command

from . import _process


ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class ToolOutput:
    """A successful run. Compiler output stays on disk until requested."""

    stdout_path: Path
    stderr_path: Path
    report_path: Path

    @property
    def stdout(self) -> str:
        return self.stdout_path.read_text(encoding="utf-8-sig", errors="replace")


def native_command(exe, args):
    """Normalize the executable and enforce the same Unreal boundary for diagnostics and producers."""
    if is_unreal_command(exe, args):
        raise ValueError("Unreal tools must be launched through tools.UnrealEditorSupport.launch. "
                         "Use run_editor_python(), run_commandlet(), build_editor(), build_plugin() "
                         "or run_unreal_pak().")
    # Explicit paths are relative to the caller. A bare program name uses PATH.
    if isinstance(exe, Path) or Path(exe).name != exe:
        exe = Path(exe).absolute()
    return [exe, *args]


def _tail(path):
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - 2400))
        return stream.read().decode("utf-8", errors="replace").strip()[-600:]


def _checked(folder, command, **options):
    try:
        report = _process.execute(Path(folder), command, **options)
    except FileNotFoundError as error:
        if not Path(options["cwd"]).is_dir():
            raise
        raise RuntimeError(f"Required program not found: {command[0]} (run: {folder})") from error
    output = ToolOutput(Path(report["stdoutPath"]), Path(report["stderrPath"]), Path(report["reportPath"]))
    if report["status"] != "passed":
        reason = report["status"]
        if "exitCode" in report:
            reason += f" ({report['exitCode']})"
        detail = "\n".join(filter(None, (_tail(output.stderr_path), _tail(output.stdout_path))))
        raise RuntimeError(f"{Path(command[0]).name} {reason}: {folder}\n{detail}")
    return output


def run_tool(folder, exe, *args, cwd=ROOT, environment=None, timeout=60) -> ToolOutput:
    """Run a non-Unreal tool with a fresh log directory and optional environment overrides.

    Use timeout=None for long builds or exports. Arguments are recorded in result.json.
    """
    return _checked(folder, native_command(exe, args), cwd=cwd, environment=environment, timeout=timeout)


def publish_dotnet(folder, project, destination, *options, cwd=None, environment=None) -> ToolOutput:
    """Publish a framework-dependent Release build without creating a NuGet package."""
    project = Path(project).absolute()
    return run_tool(folder, "dotnet", "publish", project, "-c", "Release", "--no-self-contained",
                    "-p:GeneratePackageOnBuild=false", *options, "-o", Path(destination).absolute(),
                    cwd=cwd or project.parent, environment=environment, timeout=None)


def install_wheels(folder, target, requirements) -> ToolOutput:
    """Install binary requirements with the current Python, even before psutil is available."""
    if isinstance(requirements, (str, Path)):
        requirements = [requirements]
    inputs = [arg for path in requirements for arg in ("-r", Path(path).absolute())]
    if not inputs:
        raise ValueError("Expected at least one requirements file")
    command = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--only-binary=:all:",
               "--target", Path(target).absolute(), *inputs]
    return _checked(folder, command, cwd=folder, bootstrap=True)
