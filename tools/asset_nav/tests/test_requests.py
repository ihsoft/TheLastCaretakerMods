"""Check the shared request contract without opening an installed game."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from tools.asset_nav import arguments, describe, execute
from tools.asset_nav.operations import parse_request, request_from_args


class RequestTests(unittest.TestCase):
    def test_query_defaults_agree_with_cli_for_every_operation(self):
        descriptions = json.loads(json.dumps(describe()))
        for op, spec in descriptions.items():
            with self.subTest(op=op):
                fields = {k: "42" if k == "before" else k for k, param in spec["parameters"].items()
                          if param["required"]}
                request = dict(op=op, **fields)
                parsed = arguments([op, *fields.values()])
                self.assertEqual(vars(parse_request(request)), vars(parsed))
                self.assertEqual(vars(parse_request(request_from_args(parsed))), vars(parsed))

    def test_named_arguments_preserve_types_selectors_and_multiword_values(self):
        for request, argv in (
            (dict(op="users", asset="Widget", project=["One", "Two"], depth=2),
             ["users", "Widget", "--project", "One", "--project", "Two", "--depth", "2"]),
            (dict(op="origins", asset="Widget", function="Show task", variable="Text", hops=0,
                  caller_package="Owner", mod="Extra"),
             ["origins", "Widget", "Show task", "Text", "--hops", "0", "--caller-package", "Owner", "--mod", "Extra"]),
            (dict(op="get", asset="Widget", property="Title", export=0, full=True),
             ["get", "Widget", "Title", "--export", "0", "--full"]),
            (dict(op="schema-diff", before="1", after="2", type="Class", users=True, limit=5),
             ["schema-diff", "1", "2", "--type", "Class", "--users", "--limit", "5"]),
        ):
            with self.subTest(request=request):
                parsed = arguments(argv)
                self.assertEqual(vars(parse_request(request)), vars(parsed))
                self.assertEqual(vars(parse_request(request_from_args(parsed))), vars(parsed))

    def test_invalid_requests_cannot_start_maintenance_print_or_exit_the_host(self):
        invalid = [
            None, {}, {"op": "build"}, {"op": "index-mod"}, {"op": "index-project"},
            dict(op="users"), dict(op="users", asset="A", depth=True),
            dict(op="users", asset="A", depth=0), dict(op="users", asset="A", kind="invalid"),
            dict(op="users", asset="A", mod="One", project="Two"),
            dict(op="project-diff", project=["One", "Two"]),
            dict(op="get", asset="A", property="X", export=0, cdo=True),
            dict(op="schema-diff", before="bad"), dict(op="find", fragment="A", rebuild=True),
        ]
        output = StringIO()
        with redirect_stderr(output), redirect_stdout(output), patch("tools.asset_nav.queries.query") as run:
            for request in invalid:
                with self.subTest(request=request), self.assertRaises(ValueError):
                    execute(request)
            run.assert_not_called()
            execute(dict(op="find", fragment="--help"))
            self.assertEqual(run.call_args.args[0].names, ["--help"])
        self.assertEqual(output.getvalue(), "")
