"""Hard memory limits for deliberate diagnostics of a native process tree."""

from contextlib import contextmanager
import os
from pathlib import Path
import sys
import time
from uuid import uuid4


def limited_tree(memory_bytes, report):
    if sys.platform == "win32":
        return _windows_job(memory_bytes, report)
    if sys.platform == "linux":
        return _linux_group(memory_bytes, report)
    raise RuntimeError("Native memory diagnostics require Windows or Linux with delegated cgroup v2")


@contextmanager
def _windows_job(memory_bytes, report):
    import ctypes as c
    from ctypes import wintypes as w

    # JOBOBJECT_EXTENDED_LIMIT_INFORMATION from the Windows SDK.
    class Limits(c.Structure):
        _fields_ = [
            ("process_time", c.c_int64), ("job_time", c.c_int64), ("flags", w.DWORD),
            ("min_working_set", c.c_size_t), ("max_working_set", c.c_size_t),
            ("active_limit", w.DWORD), ("affinity", c.c_size_t), ("priority", w.DWORD),
            ("scheduling", w.DWORD), ("io", c.c_uint64 * 6),
            ("process_memory", c.c_size_t), ("job_memory", c.c_size_t),
            ("peak_process", c.c_size_t), ("peak_job", c.c_size_t),
        ]

    kernel = c.WinDLL("kernel32", use_last_error=True)

    def api(name, result, *args):
        fn = getattr(kernel, name)
        fn.restype, fn.argtypes = result, args
        return fn

    def check(value):
        if not value:
            raise c.WinError(c.get_last_error())
        return value

    if c.sizeof(c.c_void_p) != 8:
        raise RuntimeError("Memory diagnostics require 64-bit Python on Windows")
    create = api("CreateJobObjectW", w.HANDLE, c.c_void_p, w.LPCWSTR)
    close = api("CloseHandle", w.BOOL, w.HANDLE)
    configure = api("SetInformationJobObject", w.BOOL, w.HANDLE, c.c_int, c.c_void_p, w.DWORD)
    query = api("QueryInformationJobObject", w.BOOL, w.HANDLE, c.c_int, c.c_void_p, w.DWORD, c.c_void_p)
    assign = api("AssignProcessToJobObject", w.BOOL, w.HANDLE, w.HANDLE)
    open_process = api("OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
    job = check(create(None, None))

    def launch(psutil, command, **kwargs):
        # The executable must not run or spawn children before joining the job.
        process = psutil.Popen(command, creationflags=0x00000004, **kwargs)  # CREATE_SUSPENDED
        try:
            handle = check(open_process(0x0100 | 0x0001, False, process.pid))  # SET_QUOTA | TERMINATE
            try:
                check(assign(job, handle))
            finally:
                close(handle)
            process.resume()
            return process
        except BaseException:
            process.kill()
            process.wait()
            raise

    try:
        # KILL_ON_JOB_CLOSE | JOB_MEMORY | PROCESS_MEMORY
        limits = Limits(flags=0x2000 | 0x200 | 0x100, job_memory=memory_bytes, process_memory=memory_bytes)
        extended = 9
        check(configure(job, extended, c.byref(limits), c.sizeof(limits)))
        report["memoryController"] = "windows-job"
        yield launch
        if query(job, extended, c.byref(limits), c.sizeof(limits), None):
            report["peakMemoryBytes"] = limits.peak_job
    finally:
        close(job)


def _delegated_parent(root, membership):
    # A process usually lives in a leaf. Find its closest writable delegated parent.
    entry = next((line[3:] for line in membership.read_text().splitlines()
                  if line.startswith("0::/")), None)
    if entry is None or ".." in Path(entry).parts or not (root / "cgroup.controllers").is_file():
        raise RuntimeError("Memory diagnostics require a delegated cgroup v2 with the memory controller")
    parent = root / entry.lstrip("/")
    while True:
        control = parent / "cgroup.subtree_control"
        if (os.access(parent, os.W_OK) and os.access(parent / "cgroup.procs", os.W_OK)
                and control.is_file() and "memory" in control.read_text().split()):
            return parent
        if parent == root:
            raise RuntimeError("No writable delegated cgroup v2 ancestor has memory enabled for children")
        parent = parent.parent


@contextmanager
def _linux_group(memory_bytes, report):
    parent = _delegated_parent(Path("/sys/fs/cgroup"), Path("/proc/self/cgroup"))
    group = parent / f"voyage-{uuid4().hex}"
    try:
        group.mkdir()
    except OSError as error:
        raise RuntimeError(f"Run in a writable delegated cgroup v2 with memory enabled: {error}") from error

    def launch(psutil, command, **kwargs):
        # exec preserves the PID. Avoid preexec_fn in multithreaded callers.
        enter = ("import os,sys\n"
                 "with open(sys.argv[1], 'w') as f: f.write('0')\n"
                 "os.execv(sys.argv[2], sys.argv[2:])")
        return psutil.Popen([sys.executable, "-I", "-S", "-c", enter, str(group / "cgroup.procs"), *command],
                            **kwargs)

    try:
        if not all((group / name).is_file() for name in ("memory.max", "cgroup.kill")):
            raise RuntimeError("Delegated cgroup v2 must provide memory.max and cgroup.kill")
        (group / "memory.max").write_text(str(memory_bytes))
        if (group / "memory.swap.max").is_file():
            (group / "memory.swap.max").write_text("0")
        report["memoryController"] = "cgroup-v2"
        try:
            yield launch
        finally:
            (group / "cgroup.kill").write_text("1")
            if (group / "memory.peak").is_file():
                report["peakMemoryBytes"] = int((group / "memory.peak").read_text())
            deadline = time.monotonic() + 3
            while "populated 1" in (group / "cgroup.events").read_text() and time.monotonic() < deadline:
                time.sleep(0.02)
    finally:
        group.rmdir()
