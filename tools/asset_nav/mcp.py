"""AssetNav's tools-only MCP transport. Run with python -B -m tools.asset_nav.mcp."""

from concurrent.futures import ThreadPoolExecutor
import json
import sys
from threading import Lock
import traceback

from . import mcp_tools


VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")


class Session:
    def __init__(self, output, pool):
        self.output = output
        self.pool = pool
        self.version = None
        self.ready = False
        self.lock = Lock()
        self.pending = {}

    def _write(self, **message):
        data = json.dumps(dict(jsonrpc="2.0", **message), allow_nan=False, separators=(",", ":"))
        self.output.write(data.encode() + b"\n")
        self.output.flush()

    def _error(self, rid, code, message):
        self._write(id=rid, error=dict(code=code, message=message))

    def receive(self, line):
        try:
            message = json.loads(line)
        except (ValueError, RecursionError):
            with self.lock:
                self._error(None, -32700, "Parse error")
            return
        with self.lock:
            if (not isinstance(message, dict) or message.get("jsonrpc") != "2.0"
                    or not isinstance(message.get("method"), str)):
                self._error(None, -32600, "Invalid request")
                return
            method = message["method"]
            params = message.get("params", {})
            if "id" not in message:
                if method == "notifications/initialized" and self.version:
                    self.ready = True
                elif method == "notifications/cancelled" and isinstance(params, dict):
                    target = params.get("requestId")
                    if type(target) in (str, int):
                        self.pending.pop(target, None)
                return
            rid = message["id"]
            if type(rid) not in (int, str) or rid in self.pending:
                self._error(None, -32600, "Invalid or duplicate request ID")
            elif not isinstance(params, dict):
                self._error(rid, -32602, "Expected an object for params")
            elif method == "ping":
                self._write(id=rid, result={})
            elif method == "initialize" and not self.version:
                requested = params.get("protocolVersion")
                if not isinstance(requested, str):
                    self._error(rid, -32602, "Missing protocolVersion")
                    return
                self.version = requested if requested in VERSIONS else VERSIONS[0]
                self._write(id=rid, result=dict(
                    protocolVersion=self.version, serverInfo=dict(name="assetnav", version="1.0"),
                    capabilities=dict(tools={}),
                    instructions="Query Voyage assets, saved projects and registered cooked mods. "
                                 "Use find for packages, paks for files, pak_search for settings and translations, "
                                 "registry for primary IDs. Queries refresh on demand. Check coverage and gaps. "
                                 "For mod work use public tools and focused asset inspection."))
            elif not self.ready:
                self._error(rid, -32002, "Initialize AssetNav first")
            elif method == "tools/list":
                self._write(id=rid, result=dict(tools=mcp_tools.tools()))
            elif method == "tools/call":
                self._submit(rid, params)
            else:
                self._error(rid, -32601, "Method not found")

    def _submit(self, rid, params):
        name = params.get("name")
        arguments = params.get("arguments", {})
        meta = params.get("_meta", {})
        if not isinstance(name, str) or name not in mcp_tools.NAMES:
            self._error(rid, -32602, "Unknown AssetNav tool")
            return
        if not isinstance(arguments, dict) or not isinstance(meta, dict):
            self._error(rid, -32602, "Expected objects for arguments and _meta")
            return
        # Cancellation detaches a caller. It must never abort a shared refresh
        # or deliver its eventual result to a different call reusing the ID.
        ticket = self.pending[rid] = object()
        self.pool.submit(self._call, rid, ticket, name, arguments, meta.get("progressToken"))

    def _call(self, rid, ticket, name, arguments, token):
        count = 0

        def progress(message):
            nonlocal count
            if type(token) in (int, str):
                with self.lock:
                    if self.pending.get(rid) is ticket:
                        count += 1
                        self._write(method="notifications/progress", params=dict(
                            progressToken=token, progress=count, message=message))

        with self.lock:
            if self.pending.get(rid) is not ticket:
                return
        try:
            result = mcp_tools.call(name, arguments, progress)
            if self.version < "2025-06-18":
                result.pop("structuredContent", None)
        except Exception:
            traceback.print_exc(file=sys.stderr)
            result = None
        with self.lock:
            if self.pending.get(rid) is ticket:
                del self.pending[rid]
                if result is None:
                    self._error(rid, -32603, "AssetNav internal error")
                else:
                    self._write(id=rid, result=result)


def serve(source, output):
    # Keep the reader responsive to pings and cancellation during long builds.
    with ThreadPoolExecutor(max_workers=4) as pool:
        session = Session(output, pool)
        for line in source:
            session.receive(line)


if __name__ == "__main__":
    serve(sys.stdin.buffer, sys.stdout.buffer)
