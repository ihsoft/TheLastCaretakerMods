"""Cross-platform process checks for Unreal and the game."""

import os
import sys

if __package__:
    from .python_packages import use_local_packages
else:  # Standalone Unreal queue and BlueprintText entry points.
    from python_packages import use_local_packages


def process_api():
    use_local_packages()
    try:
        import psutil
    except ModuleNotFoundError as error:
        if error.name != "psutil":
            raise
        raise RuntimeError("Process checks require psutil. Install with "
                           "python -m pip install -r tools/requirements-processes.txt") from error
    return psutil


def running_processes(*names, include_executable=False):
    psutil = process_api()
    wanted = {name.casefold() for name in names}
    if sys.platform == "linux":
        # /proc/<pid>/comm can be truncated when cmdline is inaccessible.
        wanted |= {name[:15] for name in wanted if len(name) > 15}
    matches = []
    # Refresh names even if the OS has reused a PID since the previous check.
    psutil.process_iter.cache_clear()
    found_self = False
    for proc in psutil.process_iter(["name"]):
        name = proc.info["name"]
        if not name:
            raise RuntimeError(f"Could not identify process {proc.pid}")
        if proc.pid == os.getpid():
            found_self = True
        if name.casefold() in wanted:
            record = dict(name=name, pid=proc.pid)
            if include_executable:
                try:
                    record["executablePath"] = proc.exe()
                except psutil.Error:
                    record["executablePath"] = None
            matches.append(record)
    if not found_self:
        raise RuntimeError("Could not enumerate running processes")
    return matches


def game_processes(*, details=False):
    """Observe the same Voyage processes for diagnostics and installation safety."""
    return running_processes("Voyage.exe", "VoyageSteam-Win64-Shipping.exe", "Voyage", "VoyageSteam-Linux-Shipping",
                             include_executable=details)
