"""Exercise the AssetNav stdio boundary without an installed game or a worker."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr
from io import BytesIO, StringIO
import json
import re
from threading import Event
import unittest
from unittest.mock import patch

from tools.asset_nav import describe, mcp, mcp_tools, shared


def message(method, rid=None, **params):
    request = dict(jsonrpc="2.0", method=method, params=params)
    if rid is not None:
        request["id"] = rid
    return json.dumps(request).encode() + b"\n"


def handshake(version="2025-11-25"):
    return [message("initialize", 0, protocolVersion=version, capabilities={},
                    clientInfo=dict(name="test", version="1")), message("notifications/initialized")]


def exchange(*requests):
    output = BytesIO()
    mcp.serve(BytesIO(b"".join(requests)), output)
    return [json.loads(line) for line in output.getvalue().splitlines()]


class McpTests(unittest.TestCase):
    def test_discovery_tracks_query_contract_without_starting_service(self):
        with patch.object(shared, "_exchange", side_effect=AssertionError("started service")):
            init, listing = exchange(*handshake("unknown"), message("tools/list", 1))
        self.assertEqual(init["result"]["protocolVersion"], mcp.VERSIONS[0])
        tools = {tool["name"]: tool["inputSchema"] for tool in listing["result"]["tools"]}
        specs = describe()
        self.assertEqual(len(tools), len(specs))
        for op, spec in specs.items():
            schema = tools[op.replace("-", "_")]
            params = spec["parameters"]
            self.assertEqual(set(schema["properties"]), set(params))
            self.assertEqual(set(schema["required"]), {k for k, v in params.items() if v["required"]})
            self.assertFalse(schema["additionalProperties"])
        self.assertEqual(tools["project_diff"]["properties"]["project"]["type"], "string")
        self.assertEqual(tools["users"]["properties"]["project"]["anyOf"][1]["type"], "array")
        self.assertEqual(tools["users"]["properties"]["depth"]["minimum"], 1)
        self.assertIn(0, tools["compare"]["properties"]["depth"]["enum"])

    def test_short_page_default_matches_discovery_and_respects_explicit_limit(self):
        schemas = {t["name"]: t["inputSchema"] for t in mcp_tools.tools()}
        with patch.object(shared, "execute", return_value={}) as run:
            for name in mcp_tools._SHORT_PAGES:
                default = schemas[name]["properties"]["limit"]["default"]
                mcp_tools.call(name, {}, None)
                self.assertEqual(run.call_args.args[0]["limit"], default)
                mcp_tools.call(name, {"limit": 27}, None)
                self.assertEqual(run.call_args.args[0]["limit"], 27)
        self.assertNotIn("default", describe()["bindings"]["parameters"]["limit"])

    def test_cross_references_use_published_mcp_names(self):
        descriptions = {t["name"]: t["description"] for t in mcp_tools.tools()}
        self.assertLessEqual(mcp_tools._HINTS.keys(), descriptions.keys())
        for name, text in descriptions.items():
            for target in re.findall(r"`([^`]+)`", text):
                self.assertIn(target, descriptions, name)
                self.assertNotEqual(target, name)
        self.assertIn("`native_field`", descriptions["writes"])
        self.assertIn("`native_sites`", descriptions["bindings"])

    def test_untrusted_arguments_cannot_choose_another_query_or_control_the_worker(self):
        with patch.object(shared, "_exchange") as transport:
            responses = exchange(
                b"{\n", message("tools/list", 7), *handshake(),
                message("tools/call", 1, name="stop"),
                message("tools/call", 2, name="projects", arguments=dict(op="index-mod")),
                message("tools/call", 3, name="users", arguments=dict(asset="A", depth=True)),
                message("tools/call", 4, name="find", arguments=dict(fragment="A", mod="B", project="C")),
                message("ping", 5))
            transport.assert_not_called()
        replies = {item["id"]: item for item in responses}
        self.assertEqual(replies[None]["error"]["code"], -32700)
        self.assertEqual(replies[7]["error"]["code"], -32002)
        self.assertEqual(replies[1]["error"]["code"], -32602)
        for rid in (2, 3, 4):
            self.assertTrue(replies[rid]["result"]["isError"])
        self.assertEqual(replies[5]["result"], {})

    def test_progress_and_results_survive_json_framing(self):
        def execute(request, *, progress):
            progress("waiting")
            progress("indexing")
            return dict(request=request, value="line one\nline two")

        with patch.object(shared, "execute", side_effect=execute):
            _, first, second, reply = exchange(*handshake(), message(
                "tools/call", "a", name="native_sites", arguments=dict(name="Changed"),
                _meta=dict(progressToken=0)))
        self.assertEqual([first["params"]["progress"], second["params"]["progress"]], [1, 2])
        self.assertEqual(second["params"]["progressToken"], 0)
        self.assertEqual(reply["id"], "a")
        result = reply["result"]
        self.assertEqual(result["structuredContent"], json.loads(result["content"][0]["text"]))
        self.assertEqual(result["structuredContent"]["request"], dict(op="native-sites", name="Changed"))

    def test_only_a_pre_dispatch_failure_can_fall_back(self):
        with (patch.object(mcp_tools.queries, "execute", return_value=dict(ok=True)) as direct,
              patch.object(shared, "execute", side_effect=[shared.NotConnected("offline"),
                                                          shared.Unavailable("lost response")]),
              redirect_stderr(StringIO()) as log):
            for error in (False, True):
                _, reply = exchange(*handshake(), message("tools/call", 1, name="projects"))
                self.assertEqual(bool(reply["result"].get("isError")), error)
            direct.assert_called_once()
            self.assertIn("offline", log.getvalue())

    def test_cancellation_suppresses_late_progress_and_result_but_allows_ping(self):
        started, release = Event(), Event()
        output = BytesIO()

        def execute(request, *, progress):
            started.set()
            if not release.wait(5):
                raise AssertionError("blocked reader")
            progress("late")
            return dict(done=True)

        with patch.object(shared, "execute", side_effect=execute), ThreadPoolExecutor(1) as pool:
            session = mcp.Session(output, pool)
            for line in handshake():
                session.receive(line)
            try:
                session.receive(message("tools/call", 1, name="projects", _meta=dict(progressToken="long")))
                self.assertTrue(started.wait(5))
                session.receive(message("notifications/cancelled", requestId=1))
                session.receive(message("ping", 2))
            finally:
                release.set()
        self.assertEqual([json.loads(row)["id"] for row in output.getvalue().splitlines()], [0, 2])
