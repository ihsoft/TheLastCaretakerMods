"""Single launch boundary for editor work, builds and UnrealPak.

Use a fresh output directory, or name a step inside a shared evidence directory.
Hold an outer engine_slot for a multi-step transaction. Each launch also queues
standalone calls and inherits a live outer lease.
"""

from pathlib import Path
import re

from tools.coordination.unreal import engine_slot
from tools.runtime._process import execute

from .host import current_host

ROOT = Path(__file__).resolve().parents[2]


class UnrealError(RuntimeError):
    def __init__(self, message, returncode):
        super().__init__(message)
        self.returncode = returncode


def _engine(engine):
    if engine is None:
        from .prepare import selected_engine
        return selected_engine()
    return Path(engine)


def engine_error_detail(text):
    """Keep the first compiler failure visible alongside the command's stop reason."""
    errors = []
    for line in text.splitlines():
        match = re.search(r'Log(Temp|Blueprint): Error:\s*(.*)', line)
        if match:
            error = (match[1], match[2].strip())
            if error not in errors:
                errors.append(error)
    if not errors:
        return ''
    compiler = next((message for channel, message in errors
                     if channel == 'Blueprint' and '[Compiler]' in message), None)
    if compiler:
        stop = next((message for channel, message in reversed(errors)
                     if channel == 'Temp'), errors[-1][1])
        details = [('first compiler error', compiler)]
        if stop != compiler:
            details.append(('stop', stop))
    else:
        details = [('', message) for _, message in errors[-2:]]
    # Bound each message separately so a long compiler error cannot hide the stop.
    return ': ' + ' | '.join((label + ': ' if label else '') +
                            (message if len(message) <= 300 else message[:297] + '...')
                            for label, message in details)


def _run(command, *, output, name=None, log=None, timeout=None, environment=None, capture=True):
    label = name or output.name
    with engine_slot(f"{label} ({output})"):
        report = execute(output, command, cwd=ROOT, timeout=timeout, environment=environment,
                         name=name, capture=capture)
    if report["status"] == "passed":
        return
    code = report.get("exitCode")
    reason = str(code) if code is not None else report["status"]
    logs = [Path(p) for p in (log, report["stderrPath"], report["stdoutPath"]) if p and Path(p).is_file()]
    diagnostic = logs[0] if logs else report["reportPath"]
    detail = ""
    for path in dict.fromkeys(logs):
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        if compiler := engine_error_detail(text):
            diagnostic, detail = path, compiler
            break
        if not detail and text.strip():
            diagnostic, detail = path, ": " + text.strip()[-600:]
    raise UnrealError(f"{label} failed ({reason}){detail}; diagnostic: {diagnostic}", code)


def _editor(project, args, *, output, engine, name, log, timeout, environment, full_editor, capture, local_ddc):
    editor = current_host().editor(_engine(engine), commandlet=not full_editor)
    log = log or output / (f"{name}-unreal.log" if name else "unreal.log")
    command = [editor, project, *args, "-unattended", "-nop4", "-nosplash", "-nullrhi"]
    if local_ddc:
        command.append("-ddc=NoZenLocalFallback")
    command.append(f"-abslog={log}")
    _run(command, output=output, name=name, log=log, timeout=timeout, environment=environment, capture=capture)


def run_commandlet(project, commandlet, *arguments, output, engine=None, name=None, log=None,
                   timeout=None, environment=None, capture=True, local_ddc=False):
    """Run a named commandlet. For Python use run_editor_python."""
    if not re.fullmatch(r"[A-Za-z0-9_]+", commandlet) or commandlet.lower() == "pythonscript":
        raise ValueError("Expected a commandlet name. Use run_editor_python for scripts")
    _editor(project, [f"-run={commandlet}", *arguments], output=output, engine=engine, name=name,
            log=log, timeout=timeout, environment=environment, full_editor=False, capture=capture,
            local_ddc=local_ddc)


def run_editor_python(project, script, *, output, engine=None, name=None, log=None, timeout=None,
                      environment=None, plugins=(), disabled_plugins=(), utilities=True,
                      full_editor=False, local_ddc=False, arguments=()):
    """Run a script inside Unreal. Use full_editor only for editor lifecycle or tick dependencies."""
    enabled = ["PythonScriptPlugin"]
    if utilities:
        enabled.append("EditorScriptingUtilities")
    enabled.extend(plugins)
    if not all(re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", p) for p in (*enabled, *disabled_plugins)):
        raise ValueError("Expected individual Unreal plugin names")
    args = ["-EnablePlugins=" + ",".join(dict.fromkeys(enabled))]
    if disabled_plugins:
        if {p.casefold() for p in enabled}.intersection(p.casefold() for p in disabled_plugins):
            raise ValueError("Cannot disable a required Python plugin")
        args.append("-DisablePlugins=" + ",".join(disabled_plugins))
    if full_editor:
        args.extend([f"-ExecutePythonScript={script}", "-RenderOffscreen"])
    else:
        args.extend(["-run=pythonscript", f"-script={script}"])
    _editor(project, [*args, *arguments], output=output, engine=engine, name=name, log=log,
            timeout=timeout, environment=environment, full_editor=full_editor, capture=True, local_ddc=local_ddc)


def build_editor(project, target, *arguments, output, engine=None, name="build"):
    command = current_host().build_editor(_engine(engine), target, project, *arguments)
    _run(command, output=output, name=name)


def build_plugin(plugin, destination, *, output, engine=None):
    command = current_host().build_plugin(_engine(engine), plugin, destination)
    _run(command, output=output, name="build")


def run_unreal_pak(*arguments, output, engine=None, timeout=180):
    """Run UnrealPak and retain both streams for format-specific verification."""
    log = output / "unreal.log"
    command = [current_host().unreal_pak(_engine(engine)), *arguments, "-unattended", "-nop4",
               "-NoCrashDialog", "-LANGUAGE=en", f"-abslog={log}"]
    _run(command, output=output, timeout=timeout, log=log)
    return (output / "stdout.log").read_text(encoding="utf-8-sig", errors="replace")
