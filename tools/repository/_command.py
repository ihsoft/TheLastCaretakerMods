"""One Git process boundary, usable before any optional packages are installed."""

import os
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parents[2]


def check_environment():
    if any(os.environ.get(k) for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
                                      "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES")):
        raise ValueError("Unset Git repository/index overrides before accessing a checkout")


def git(root, *args, read_only=False, trusted=None, pathspecs=False, stdout=subprocess.PIPE):
    check_environment()
    command = ["git"]
    if read_only:
        command.append("--no-optional-locks")
    if trusted is not None:
        command.extend(("-c", f"safe.directory={trusted.as_posix()}"))
    if not pathspecs:
        command.append("--literal-pathspecs")
    # Preserve empty GIT_CONFIG_VALUE_n entries even after Python temporarily
    # patched the process environment on Windows. Path selection belongs to the API.
    env = dict(os.environ)
    for variable in ("GIT_LITERAL_PATHSPECS", "GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS"):
        env.pop(variable, None)
    try:
        result = subprocess.run([*command, *args], cwd=root, env=env, stdout=stdout, stderr=subprocess.PIPE)
    except FileNotFoundError as error:
        if not root.is_dir():
            raise
        raise RuntimeError("Git is required. Install Git and make it available on PATH.") from error
    if result.returncode:
        detail = (result.stderr or result.stdout or b"").decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git {args[0]} failed ({result.returncode}) in {root}: {detail}")
    return result.stdout


def check_root(root, *, trusted=None):
    path = git(root, "rev-parse", "--show-toplevel", read_only=True, trusted=trusted)
    top = Path(os.fsdecode(path.rstrip(b"\r\n")))
    if top.resolve() != root:
        raise ValueError(f"Unexpected Git checkout: {top}")
