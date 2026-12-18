"""Check the boundaries between shared queries, local maintenance and server controls."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from threading import Event
import unittest
from unittest.mock import MagicMock, patch

from tools.asset_nav import cli, queries, server, shared


class Reply:
    def __init__(self):
        self.frames = []

    def send_bytes(self, data):
        self.frames.append(json.loads(data))


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.worker = server.Server(shared.FOLDER)
        self.request = dict(protocol=shared.PROTOCOL, query=dict(op="find", fragment="Widget"))

    def control(self, action):
        pipe = Reply()
        self.worker._request(pipe, dict(protocol=shared.PROTOCOL, control=action))
        return pipe.frames[0]["result"]

    def test_other_reads_continue_and_stop_drains_an_active_query(self):
        started, release = Event(), Event()

        def execute(request, *, progress):
            if request["fragment"] == "Widget":
                progress("indexing")
                started.set()
                self.assertTrue(release.wait(5))
            return request["fragment"]

        first, other, rejected = Reply(), Reply(), Reply()
        with patch.object(queries, "execute", side_effect=execute), ThreadPoolExecutor(1) as pool:
            task = pool.submit(self.worker._request, first, self.request)
            try:
                self.assertTrue(started.wait(5))
                self.worker._request(other, dict(protocol=shared.PROTOCOL, query=dict(op="find", fragment="HUD")))
                self.assertEqual(other.frames, [dict(result="HUD")])
                self.assertEqual(self.control("stop")["active"], 1)
                self.worker._request(rejected, self.request)
                self.assertEqual(rejected.frames, [dict(restart=True)])
            finally:
                release.set()
            task.result()
        self.assertEqual(first.frames, [dict(progress="indexing"), dict(result="Widget")])
        self.assertEqual(self.control("status")["active"], 0)

    def test_status_does_not_reset_idle_time_and_code_change_precedes_dispatch(self):
        last = self.worker.last
        self.assertEqual(self.control("status")["state"], "running")
        self.assertEqual(last, self.worker.last)
        with patch.object(server, "_sources", return_value={}), patch.object(queries, "execute") as run:
            reply = Reply()
            self.worker._request(reply, self.request)
            self.assertEqual(reply.frames, [dict(restart=True)])
            run.assert_not_called()

    def test_only_a_query_can_start_the_worker(self):
        with patch.object(shared, "_connect", return_value=None), patch.object(shared, "_start") as start:
            for action in ("status", "stop"):
                self.assertEqual(shared.control(action)["state"], "offline")
            for op in ("stop", "build", "index-project", "index-mod"):
                with self.assertRaises(ValueError):
                    shared.execute(dict(op=op))
            start.assert_not_called()

    def test_cli_falls_back_only_before_dispatch_and_keeps_stdout_json(self):
        out, err = StringIO(), StringIO()
        with (patch("sys.argv", ["asset_nav", "find", "Widget"]),
              patch.object(cli, "query", return_value=dict(total=1)) as direct,
              redirect_stdout(out), redirect_stderr(err)):
            with patch.object(shared, "_connect", side_effect=PermissionError("private pipe")):
                self.assertEqual(cli.main(), 0)
                self.assertEqual(json.loads(out.getvalue()), dict(total=1))
                self.assertIn("private pipe", err.getvalue())
            pipe = MagicMock()
            pipe.recv_bytes.side_effect = EOFError
            with patch.object(shared, "_connect", return_value=pipe):
                self.assertEqual(cli.main(), 1)
            pipe.send_bytes.assert_called_once()
            direct.assert_called_once()

    def test_explicit_direct_mode_and_maintenance_never_contact_the_server(self):
        with patch.object(shared, "_connect") as connect, redirect_stdout(StringIO()):
            for argv, function in ((["--direct", "find", "Widget"], "query"), (["build"], "build"),
                                   (["index-mod", "One", "One.utoc"], "index_mod"),
                                   (["index-project", "--all"], "index_project")):
                with (patch("sys.argv", ["asset_nav", *argv]),
                      patch.object(cli, function, return_value=dict(state="complete")) as run):
                    self.assertEqual(cli.main(), 0)
                    run.assert_called_once()
            connect.assert_not_called()
