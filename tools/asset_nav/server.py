"""Shared AssetNav query worker. Locks and endpoint files belong to one checkout."""

from concurrent.futures import ThreadPoolExecutor
from multiprocessing import AuthenticationError, connection
import json
import os
from pathlib import Path
import secrets
from threading import Condition, Thread
import time
import traceback

from tools.coordination.locks import try_lock
from tools.voyage_tools.native import BIN
from tools.voyage_tools.paths import REPO
from . import queries, shared


def _sources():
    # A resident Python process cannot reload an already loaded CUE4Parse assembly.
    tools = Path(__file__).resolve().parent.parent
    paths = [path for folder in (tools / "asset_nav", tools / "voyage_tools")
             for path in folder.glob("*.py")]
    paths.extend((tools / "runtime").glob("*.py"))
    paths.append(tools / "coordination/locks.py")
    paths.append(BIN / "CUE4Parse/publish-manifest.json")
    versions = {}
    for path in paths:
        try:
            stat = path.stat()
            versions[path] = (stat.st_size, stat.st_mtime_ns)
        except FileNotFoundError:
            continue
    return versions


def _send(pipe, **message):
    pipe.send_bytes(json.dumps(message).encode())


def _error(pipe, error):
    try:
        _send(pipe, error=f"{type(error).__name__}: {error}")
    except OSError:
        traceback.print_exc()


class Server:
    def __init__(self, folder, *, idle=900):
        self.folder = folder
        self.idle = idle
        self.key = secrets.token_bytes(32)
        self.sources = _sources()
        self.condition = Condition()
        self.active = 0
        self.last = time.monotonic()
        self.stopping = False

    def _info(self):
        return dict(state="stopping" if self.stopping else "running", root=str(REPO),
                    pid=os.getpid(), active=self.active, idleSeconds=self.idle,
                    protocol=shared.PROTOCOL)

    def _request(self, pipe, message, jobs):
        """Handle controls here. Return a future when a query takes ownership of the pipe."""
        if not isinstance(message, dict) or message.get("protocol") != shared.PROTOCOL:
            raise ValueError("Incompatible AssetNav protocol. Stop the old server.")
        if "control" in message:
            if message["control"] not in ("status", "stop"):
                raise ValueError("Unknown server command")
            with self.condition:
                if message["control"] == "stop":
                    self.stopping = True
                    self.condition.notify_all()
                result = self._info()
            _send(pipe, result=result)
            return
        request = message.get("query")
        changed = self.sources != _sources()
        with self.condition:
            if changed or self.stopping:
                self.stopping = True
                self.condition.notify_all()
                _send(pipe, restart=True)
                return
            job = jobs.submit(self._query, pipe, request)
            self.active += 1
            return job

    def _query(self, pipe, request):
        def report(text):
            try:
                _send(pipe, progress=text)
            except OSError:
                # The caller may have gone away during a shared rebuild.
                pass

        try:
            result = queries.execute(request, progress=report)
            _send(pipe, result=result)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as error:
            _error(pipe, error)
        finally:
            with self.condition:
                self.active -= 1
                self.last = time.monotonic()
                self.condition.notify_all()
            pipe.close()

    def _handle(self, pipe, jobs):
        job = None
        try:
            connection.deliver_challenge(pipe, self.key)
            connection.answer_challenge(pipe, self.key)
            if not pipe.poll(5):
                return
            message = json.loads(pipe.recv_bytes(shared.REQUEST_LIMIT))
            job = self._request(pipe, message, jobs)
        except (AuthenticationError, EOFError, BrokenPipeError, ConnectionResetError):
            return
        except Exception as error:
            _error(pipe, error)
        finally:
            if job is None:
                pipe.close()

    def _watch(self, address):
        with self.condition:
            while not self.stopping:
                remaining = self.idle - (time.monotonic() - self.last)
                if not self.active and remaining <= 0:
                    self.stopping = True
                    break
                self.condition.wait(None if self.active else remaining)
            self.condition.wait_for(lambda: not self.active)
        # Wake the blocking accept on either a Windows pipe or a Unix socket.
        with connection.Client(address, family=shared.FAMILY):
            pass

    def run(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        lock = try_lock(self.folder / "worker.lock")
        if lock is None:
            raise RuntimeError("A worker already owns this AssetNav checkout")
        endpoint = self.folder / "endpoint.json"
        with lock, connection.Listener(family=shared.FAMILY, backlog=32) as listener:
            # A restricted Windows process may create a pipe that it cannot
            # open, even locally. Check before advertising or starting threads.
            if os.name == "nt":
                try:
                    with connection.Client(listener.address, family=shared.FAMILY), listener.accept():
                        pass
                except OSError:
                    raise SystemExit(3)
            temp = endpoint.with_suffix(".tmp")
            temp.unlink(missing_ok=True)
            with os.fdopen(os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as stream:
                json.dump(dict(address=listener.address, key=self.key.hex()), stream)
            temp.replace(endpoint)
            try:
                Thread(target=self._watch, args=(listener.address,), daemon=True).start()
                # Never queue authentication, status or stop behind a catalog build.
                # Drain incoming connections before closing the query pool.
                with ThreadPoolExecutor(max_workers=12) as jobs, ThreadPoolExecutor(max_workers=4) as incoming:
                    while True:
                        pipe = listener.accept()
                        if self.stopping and not self.active:
                            pipe.close()
                            break
                        incoming.submit(self._handle, pipe, jobs)
            finally:
                endpoint.unlink(missing_ok=True)


if __name__ == "__main__":
    Server(shared.FOLDER).run()
