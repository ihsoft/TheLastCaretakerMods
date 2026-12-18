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
        self.closed = False

    def send_bytes(self, data):
        if self.closed:
            raise BrokenPipeError()
        self.frames.append(json.loads(data))

    def close(self):
        self.closed = True


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.worker = server.Server(shared.FOLDER)
        self.jobs = self.enterContext(ThreadPoolExecutor(2))
        self.request = dict(protocol=shared.PROTOCOL, query=dict(op="find", fragment="Widget"))

    def control(self, action):
        pipe = Reply()
        self.worker._request(pipe, dict(protocol=shared.PROTOCOL, control=action), self.jobs)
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
        with patch.object(queries, "execute", side_effect=execute):
            task = self.worker._request(first, self.request, self.jobs)
            try:
                self.assertTrue(started.wait(5))
                message = dict(protocol=shared.PROTOCOL, query=dict(op="find", fragment="HUD"))
                self.worker._request(other, message, self.jobs).result(5)
                self.assertEqual(other.frames, [dict(result="HUD")])
                self.assertEqual(self.control("stop")["active"], 1)
                self.worker._request(rejected, self.request, self.jobs)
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
            self.worker._request(reply, self.request, self.jobs)
            self.assertEqual(reply.frames, [dict(restart=True)])
            run.assert_not_called()

    def test_status_and_stop_respond_while_an_accepted_query_is_queued(self):
        started, release = Event(), Event()

        def execute(request, *, progress):
            started.set()
            self.assertTrue(release.wait(5))
            return dict(done=True)

        with (patch.object(queries, "execute", side_effect=execute),
              patch.object(server.connection, "deliver_challenge"),
              patch.object(server.connection, "answer_challenge"),
              ThreadPoolExecutor(1) as jobs, ThreadPoolExecutor(1) as incoming):
            def deliver(**params):
                pipe = Reply()
                pipe.poll = lambda timeout: True
                pipe.recv_bytes = lambda limit: json.dumps(dict(protocol=shared.PROTOCOL, **params)).encode()
                incoming.submit(self.worker._handle, pipe, jobs).result(2)
                return pipe

            try:
                first = deliver(query=self.request["query"])
                self.assertTrue(started.wait(2))
                second = deliver(query=dict(op="projects"))
                self.assertEqual(deliver(control="status").frames[0]["result"]["active"], 2)
                self.assertEqual(deliver(control="stop").frames[0]["result"]["state"], "stopping")
                self.assertFalse(first.closed or second.closed)
                self.assertEqual(deliver(query=self.request["query"]).frames, [dict(restart=True)])
            finally:
                release.set()
        for reply in (first, second):
            self.assertTrue(reply.closed)
            self.assertEqual(reply.frames, [dict(result=dict(done=True))])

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
