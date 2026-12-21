"""Client for the checkout's AssetNav worker. Only queries may start it."""

import json
from multiprocessing import AuthenticationError, connection
import os
import subprocess
import sys
import time

from tools.coordination.locks import try_lock
from tools.voyage_tools.paths import REPO
from .operations import parse_request


FOLDER = REPO / "Tmp/tools/AssetNav/server"
FAMILY = "AF_PIPE" if os.name == "nt" else "AF_UNIX"
PROTOCOL = 1
START_TIMEOUT = 15
REQUEST_LIMIT = 1024 * 1024


class Unavailable(RuntimeError):
    """No result was obtained. Never replay a request after losing its reply."""


class NotConnected(Unavailable):
    """Failure before sending a query. A direct invocation is still safe."""


def _connect(folder):
    try:
        endpoint = json.loads((folder / "endpoint.json").read_text(encoding="utf-8"))
        address = endpoint["address"]
        if not isinstance(address, str) or not address.startswith(
                "\\\\.\\pipe\\" if FAMILY == "AF_PIPE" else "/"):
            raise ValueError("Invalid local endpoint")
        return connection.Client(address, family=FAMILY, authkey=bytes.fromhex(endpoint["key"]))
    except (FileNotFoundError, ConnectionRefusedError, EOFError, BrokenPipeError):
        return None
    except (KeyError, ValueError, TypeError, AuthenticationError) as error:
        raise NotConnected(f"Invalid AssetNav endpoint in {folder}: {error}") from error


def _launch(folder):
    # A long-lived process must not inherit the CLI or MCP host's output pipes.
    options = (dict(creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP)
               if os.name == "nt" else dict(start_new_session=True))
    with (folder / "startup.log").open("wb") as log:
        return subprocess.Popen([sys.executable, "-B", "-m", "tools.asset_nav.server"],
                                cwd=REPO, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                                close_fds=True, **options)


def _start(folder, deadline):
    folder.mkdir(parents=True, exist_ok=True)
    while time.monotonic() < deadline:
        lock = try_lock(folder / "start.lock")
        if lock is None:
            time.sleep(.05)
            continue
        with lock:
            pipe = _connect(folder)
            if pipe:
                return pipe
            worker = _launch(folder)
            while time.monotonic() < deadline:
                pipe = _connect(folder)
                if pipe:
                    return pipe
                if worker.poll() == 3:
                    raise NotConnected("Local AssetNav pipes are unavailable in this environment")
                if worker.returncode is not None:
                    break
                time.sleep(.05)
            break
    raise NotConnected(f"Cannot start AssetNav. Check {folder / 'startup.log'}")


def _exchange(message, *, progress=None, start=False):
    data = json.dumps(dict(message, protocol=PROTOCOL)).encode()
    if len(data) > REQUEST_LIMIT:
        raise ValueError("AssetNav server request exceeds 1 MiB")
    deadline = time.monotonic() + START_TIMEOUT
    while True:
        try:
            pipe = _connect(FOLDER)
            if pipe is None:
                if not start:
                    return dict(state="offline", root=str(REPO))
                pipe = _start(FOLDER, deadline)
        except OSError as error:
            raise NotConnected(f"Cannot connect to AssetNav: {error}") from error
        with pipe:
            try:
                pipe.send_bytes(data)
                while True:
                    reply = json.loads(pipe.recv_bytes())
                    if "progress" in reply:
                        if progress:
                            progress(reply["progress"])
                    elif "error" in reply:
                        raise ValueError(reply["error"])
                    elif "result" in reply:
                        return reply["result"]
                    elif reply.get("restart") and start:
                        break  # Explicit rejection before dispatch. No query ran.
                    else:
                        raise Unavailable("Unexpected AssetNav server response")
            except (EOFError, OSError) as error:
                raise Unavailable("AssetNav disconnected after dispatch. Check server status before retrying.") from error
        if time.monotonic() >= deadline:
            raise NotConnected("The previous AssetNav server is still draining")
        time.sleep(.1)


def execute(request, *, progress=None):
    """Run a typed query with optional progress and no timeout on legitimate indexing."""
    parse_request(request)
    return _exchange(dict(query=request), progress=progress, start=True)


def control(action):
    if action not in ("status", "stop"):
        raise ValueError("Expected status or stop")
    return _exchange(dict(control=action))
