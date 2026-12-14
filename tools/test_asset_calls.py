"""Protect receiver identity and event isolation in Blueprint call traversal."""

import sqlite3
from types import SimpleNamespace
import unittest

from tools import asset_call_sites, asset_logic, asset_nav
from tools.test_asset_logic import function
from tools.test_asset_nav import complete


def blueprint(name, parent=None):
    base = dict(ObjectPath=f"/Game/{parent}.0") if parent else dict(ObjectPath="/Script/Test", ObjectName="Class'Base'")
    return dict(Name=name + "_C", ClassDefaultObject=dict(ObjectPath=f"/Game/{name}.1"), SuperStruct=base)


def virtual(name):
    return dict(Token="EX_LocalVirtualFunction", Function=name)


def direct(package, name, ordinal, *args):
    return dict(Token="EX_LocalFinalFunction", Function=dict(
        ObjectName=f"Function'{package}_C:{name}'", ObjectPath=f"/Game/{package}.{ordinal}"), Parameters=args)


class CallTests(unittest.TestCase):
    def build(self, packages, schema=asset_nav.SCHEMA):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE class_types(name TEXT, parent TEXT, cpp TEXT)")
        asset_nav.prepare(self.db, dict(schema=schema), set(packages))
        asset_nav.scan(self.db, SimpleNamespace(inspect=packages.get))

    def query(self, cmd):
        return asset_logic.query(self.db, asset_nav.arguments(cmd.split()))

    def test_inherited_caller_keeps_child_dispatch_and_explicit_parent_call(self):
        self.build({
            "Parent": complete("Parent", blueprint("Parent"), {},
                               dict(function(virtual("Run"), direct("Parent", "Run", 3)), Name="Start"),
                               dict(function(virtual("Old")), Name="Run")),
            "Child": complete("Child", blueprint("Child", "Parent"), {},
                              dict(function(virtual("Start")), Name="Run"))})
        result = self.query("calltree Child Start")
        self.assertEqual(result["root"]["receiverPackage"], "/Game/Child")
        self.assertEqual([e["target"].get("package") for e in result["results"][:2]], ["/Game/Child", "/Game/Parent"])
        self.assertEqual(result["results"][2]["stop"], "already-visited")
        self.assertTrue(self.query("calltree Child Start --limit 1")["truncated"])
        edge, = self.query("callpath Child Start Run --target-package Parent")["results"]
        self.assertEqual(edge["match"], "direct")

    def test_foreign_virtual_and_broken_reference_never_fall_back_to_local_spelling(self):
        context = dict(Token="EX_Context", ObjectExpression=dict(Token="EX_LocalVariable"),
                       ContextExpression=virtual("Run"))
        self.build({"A": complete("A", blueprint("A"), {},
                                  function(context, direct("A", "Run", 99)),
                                  dict(function(virtual("Update")), Name="Run"))})
        result = self.query("callpath A Update Run")
        self.assertFalse(result["found"])
        self.assertEqual(result["stops"], {"unknown-receiver": 1, "unmatched-reference": 1})
        hint = self.query("calltree A Update")["results"][0]["nameOnly"]
        self.assertEqual(hint, dict(total=1, examples=[dict(package="/Game/A", ordinal=3)]))

    def test_distinct_event_entries_and_saved_continuations(self):
        def event(name, entry):
            return dict(function(direct("A", "ExecuteUbergraph_A", 2, dict(Token="EX_IntConst", Value=entry))),
                        Name=name)
        body = [dict(Token="EX_PushExecutionFlow", PushingAddress=90),
                dict(Token="EX_ComputedJump", CodeOffsetExpression=dict(
                    Token="EX_LocalVariable", Variable=dict(Path=["EntryPoint"]))),
                virtual("First"), dict(Token="EX_PopExecutionFlow"),
                virtual("Second"), dict(Token="EX_Jump", CodeOffset=90),
                virtual("Shared"), dict(Token="EX_Return")]
        graph = dict(function(*(dict(node, StatementIndex=i) for i, node in
                               zip((0, 5, 10, 20, 30, 40, 90, 95), body))), Name="ExecuteUbergraph_A")
        self.build({"A": complete("A", blueprint("A"), {}, graph, event("Open", 10), event("Close", 30),
                                  dict(function(virtual("Open"), virtual("Close")), Name="Both"),
                                  dict(function(), Name="Second"))})
        self.assertFalse(self.query("callpath A Open Second")["found"])
        self.assertFalse(self.query("callpath A Close Second --depth 1")["found"])
        path = self.query("callpath A Both Second")["results"]
        self.assertEqual([e["target"]["function"] for e in path], ["Close", "ExecuteUbergraph_A", "Second"])
        self.assertEqual(path[1]["target"]["entry"], 30)
        scoped = self.query("calltree A ExecuteUbergraph_A --entry 10")
        self.assertEqual([e["target"]["function"] for e in scoped["results"]], ["First", "Shared"])
        with self.assertRaisesRegex(ValueError, "invalid-entry"):
            self.query("calltree A ExecuteUbergraph_A --entry 11")

    def test_stop_at_unknown_control_transfer(self):
        flow = [(0, "EX_ComputedJump", "EntryPoint"), (1, "EX_JumpIfNot", 3),
                (2, "EX_Unknown", None), (3, "EX_Return", None), (4, "EX_CallMath", None)]
        self.assertEqual(asset_call_sites.reachable(flow, 1), ({1, 2, 3}, {"EX_Unknown"}))

    def test_same_return_address_at_distinct_push_sites_and_unbounded_push_loop(self):
        flow = [(0, "EX_ComputedJump", "EntryPoint"), (1, "EX_PushExecutionFlow", 4),
                (2, "EX_PushExecutionFlow", 4), (3, "EX_PopExecutionFlow", None), (4, "EX_Return", None)]
        self.assertEqual(asset_call_sites.reachable(flow, 1), ({1, 2, 3, 4}, set()))
        flow[2] = (2, "EX_Jump", 1)
        self.assertEqual(asset_call_sites.reachable(flow, 1), ({1, 2}, {"repeated-push"}))

    def test_upgrade_and_retry_replace_only_indexed_blueprint_sites(self):
        packages = {"A": complete("A", blueprint("A"), {}, function(virtual("First"))),
                    "B": complete("B", blueprint("B"), {}, function(dict(Token="EX_CallMath", Function=dict(
                        ObjectName="Function'Math:Abs'", ObjectPath="/Script/Test"))))}
        self.build(packages, schema=7)
        with self.db:
            self.db.execute("DROP TABLE call_info")
            self.db.execute("DROP TABLE ubergraphs")
        asset_nav.prepare(self.db, dict(schema=asset_nav.SCHEMA), set(packages))
        with self.assertRaisesRegex(ValueError, "unfinished"):
            self.query("calltree A Update")
        calls = []
        reader = SimpleNamespace(inspect=lambda name: calls.append(name) or packages[name])
        asset_nav.scan(self.db, reader)
        self.assertEqual(calls, ["A"])
        self.assertEqual(self.query("calltree B Update")["results"][0]["match"], "native")
        packages["A"] = complete("A", blueprint("A"), {}, function())
        self.db.execute("UPDATE packages SET status='partial' WHERE path='A'")
        asset_nav.scan(self.db, reader, retry=True)
        self.assertEqual(self.db.execute("SELECT count(*) FROM call_info").fetchone()[0], 0)
