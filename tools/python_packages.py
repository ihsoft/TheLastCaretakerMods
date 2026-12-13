"""Resolve optional repository-local dependencies for the current Python ABI."""

from pathlib import Path
import sys
import sysconfig


def local_packages() -> Path:
    root = Path(__file__).resolve().parents[1]
    return root / ".tools/voyage-python" / f"{sys.implementation.cache_tag}-{sysconfig.get_platform()}"


def use_local_packages():
    local = local_packages()
    if local.is_dir() and str(local) not in sys.path:
        sys.path.insert(0, str(local))
