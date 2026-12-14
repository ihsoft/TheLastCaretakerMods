"""Guard call-site identity, reaching outputs and event-specific effects."""

import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import asset_arguments, asset_interprocedural, asset_nav
from tools.test_asset_arguments import assign, param, script, slot
from tools.test_asset_calls import blueprint, direct, virtual
from tools.test_asset_logic import field
from tools.test_asset_nav import complete


def call(name, *values):
    return dict(virtual(name), Parameters=values)


def number(value):
    return dict(Token="EX_IntConst", Value=value)


class InterproceduralTests(unittest.TestCase):
    def build(self, *nodes, child=()):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE class_types(name TEXT, parent TEXT, cpp TEXT)")
        packages = {"A": complete("A", blueprint("A"), {}, *nodes),
                    "B": complete("B", blueprint("B", "A"), {}, *child)}
        asset_nav.prepare(self.db, dict(schema=asset_nav.SCHEMA), set(packages))
        asset_nav.scan(self.db, SimpleNamespace(inspect=packages.get))

    def query(self, text):
        with patch.object(asset_arguments.asset_native, "checked_report", return_value=dict(status="mapping-only")):
            return asset_interprocedural.query(self.db, asset_nav.arguments(text.split()), None, None)

    def test_return_and_output_use_only_their_own_call_and_last_writes(self):
        ret = param("Ret", "OutParm", "ReturnParm")
        self.build(script("Compute", [param("X"), ret, param("Y", "OutParm")],
                          assign(slot("Y", True), number(999)), assign(slot("Y", True), slot("X")),
                          dict(Token="EX_Return", Expression=number(5))),
                   script("Start", [], assign(slot("First"), call("Compute", number(1), slot("Saved"))),
                          assign(slot("Second"), call("Compute", number(2), slot("Other")))))
        result = self.query("origins A Start Saved --hops 2")
        output = result["results"][0]["value"]["result"]
        self.assertEqual(output["output"], "Y")
        write, = output["definitions"]
        self.assertEqual(write["value"]["argument"]["value"], 1)
        ret = self.query("origins A Start Second --hops 2")["results"][0]["value"]["result"]
        self.assertEqual(ret["definitions"][0]["value"]["value"], 5)

    def test_effects_filter_switches_and_preserve_inherited_dispatch(self):
        self.build(script("Forward", [param("Enabled")], call("Set", slot("Enabled"))),
                   script("Set", [param("Flag")], assign(field("BaseOnly"), number(1))),
                   child=(script("Start", [], call("Forward", dict(Token="EX_False")),
                                 call("Forward", dict(Token="EX_True"))),
                          script("Set", [param("Flag")],
                                 dict(Token="EX_JumpIfNot", BooleanExpression=slot("Flag"), CodeOffset=30),
                                 assign(field("Active"), number(2)), dict(Token="EX_Return"),
                                 assign(field("Inactive"), number(3)))))
        result = self.query("effects B Start")
        self.assertEqual([(r["target"], r["path"][0]["site"]["statement"]) for r in result["results"]],
                         [("Inactive", 0), ("Active", 10)])
        self.assertEqual(self.query("effects B Start --target Active")["total"], 1)
        self.assertEqual(self.query("effects B Start --hops 1")["stops"]["hops"], 2)
        self.assertTrue(self.query("effects B Start --limit 1")["truncated"])

    def test_known_flag_eliminates_overwritten_default_at_return(self):
        self.build(script("Choose", [param("Flag"), param("Y", "OutParm")],
                          assign(slot("Y", True), number(1)),
                          dict(Token="EX_JumpIfNot", BooleanExpression=slot("Flag"), CodeOffset=30),
                          assign(slot("Y", True), number(2)), dict(Token="EX_Return")),
                   script("Start", [], call("Choose", dict(Token="EX_True"), slot("First")),
                          call("Choose", dict(Token="EX_False"), slot("Second"))))
        for name, expected in [("First", 2), ("Second", 1)]:
            row, = self.query(f"origins A Start {name} --hops 1")["results"]
            write, = row["value"]["result"]["definitions"]
            self.assertEqual(write["value"]["value"], expected)

    def test_event_copies_are_scoped_by_destination_and_entry(self):
        graph = "ExecuteUbergraph_A"
        def stub(name, entry, owner):
            prop = dict(Owner=dict(ObjectPath=owner), Property=dict(Name="Saved"))
            return script(name, [param("Amount")],
                          dict(Token="EX_LetValueOnPersistentFrame", DestinationProperty=prop,
                               AssignmentExpression=slot("Amount")), direct("A", graph, 2, number(entry)))

        self.build(script(graph, [param("EntryPoint")],
                          dict(Token="EX_ComputedJump", CodeOffsetExpression=slot("EntryPoint")),
                          call("Store", slot("Saved")), dict(Token="EX_Return"),
                          assign(field("Other"), number(3))),
                   stub("First", 10, "/Game/A.2"), stub("Wrong", 10, "/Game/A.99"),
                   script("Store", [param("X")], assign(field("Total"), slot("X"))))
        row, = self.query("effects A First")["results"]
        self.assertEqual(row["target"], "Total")
        self.assertEqual(row["value"]["argument"]["name"], "Amount")
        self.assertEqual(self.query("effects A Wrong")["results"][0]["value"]["argument"]["stop"], "no-definition")
        with self.assertRaisesRegex(ValueError, "--entry"):
            self.query("effects A ExecuteUbergraph_A")

    def test_incoming_forwarding_cycle_and_unknown_target(self):
        self.build(script("Sink", [param("Number")], call("Missing")),
                   script("Forward", [param("X")], call("Sink", slot("X")), call("Forward", slot("X"))),
                   script("Start", [], call("Forward", number(7))))
        row, = self.query("origins A Sink Number --hops 3")["results"]
        recursive, start = row["forwarded"]["results"]
        self.assertEqual(recursive["stop"], "cycle")
        self.assertEqual(start["value"]["value"], 7)
        self.assertIn("no-blueprint-implementation", self.query("effects A Sink")["stops"])

    def test_value_inputs_preserve_prior_write_but_mutable_reference_does_not(self):
        self.build(script("Read", [param("X")]), script("Edit", [param("X", "ReferenceParm", "OutParm")]),
                   script("Start", [], assign(slot("N"), number(4)), call("Read", slot("N")),
                          assign(slot("Copy"), slot("N")), call("Edit", slot("N")),
                          assign(slot("Final"), slot("N"))))
        copy = self.query("origins A Start Copy --hops 2")["results"][0]["value"]
        self.assertEqual(copy["source"]["value"]["value"], 4)
        final = self.query("origins A Start Final --hops 2")["results"][0]["value"]
        self.assertEqual(final["source"]["kind"], "inout")
        self.assertIn("empty", self.query("origins A Start Final --hops 2")["stops"])

    def test_reading_a_reference_or_writing_its_member_does_not_replace_the_pointer(self):
        obj = slot("Obj", True)
        self.build(script("Update", [param("Obj", "ReferenceParm", "OutParm")],
                          assign(obj, dict(Token="EX_Self")),
                          assign(dict(Token="EX_Context", ObjectExpression=obj, ContextExpression=field("Scale")),
                                 number(2)), assign(slot("Copy"), obj), dict(Token="EX_Return")),
                   script("Start", [], call("Update", slot("Component"))))
        row, = self.query("origins A Start Component --hops 1")["results"]
        write, = row["value"]["result"]["definitions"]
        self.assertEqual(write["value"]["kind"], "self")
