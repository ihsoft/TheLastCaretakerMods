"""Check that Blueprint delegate propagation keeps caller-specific evidence."""

import sqlite3
from types import SimpleNamespace
import unittest

from tools.asset_nav import catalog, logic, cli
from tools.asset_nav.tests.test_arguments import param, script, slot
from tools.asset_nav.tests.test_calls import blueprint, virtual
from tools.asset_nav.tests.test_logic import field
from tools.asset_nav.tests.test_cli import complete


def delegate(name):
    return dict(param(name, "ConstParm", "ReferenceParm", "OutParm"), Type="DelegateProperty")


def call(name, *values):
    return dict(virtual(name), Parameters=values)


def event(name, remove=False):
    return dict(Token="EX_RemoveMulticastDelegate" if remove else "EX_AddMulticastDelegate",
                Delegate=slot("Event"), MulticastDelegate=field(name))


def bind(handler):
    return dict(Token="EX_BindDelegate", FunctionName=handler, Delegate=slot("D"), ObjectTerm=dict(Token="EX_Self"))


def byte(n):
    return dict(Token="EX_ByteConst", Value=n)


class DelegateTests(unittest.TestCase):
    def build(self, *nodes, child=()):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE class_types(name TEXT, parent TEXT, cpp TEXT)")
        packages = {"A": complete("A", blueprint("A"), {}, *nodes),
                    "B": complete("B", blueprint("B", "A"), {}, *child)}
        catalog.prepare(self.db, dict(schema=catalog.SCHEMA), set(packages))
        catalog.scan(self.db, SimpleNamespace(inspect=packages.get))

    def query(self, name, *args):
        return logic.query(self.db, cli.arguments(["bindings", name, *args]))

    def expansion(self, name, *args):
        row, = self.query(name, *args)["results"]
        self.assertIsNone(row["handler"])
        return row["propagation"]

    def test_forwarded_bind_keeps_each_flag_and_site_and_unknown_keeps_both_branches(self):
        self.build(script("Choose", [delegate("Event"), param("Flag")],
                          dict(Token="EX_JumpIfNot", BooleanExpression=slot("Flag"), CodeOffset=30),
                          event("First"), dict(Token="EX_Return"), event("Second", remove=True)),
                   script("Forward", [delegate("Input"), param("Enabled")],
                          call("Choose", slot("Input"), slot("Enabled"))),
                   script("Caller", [param("Unknown")],
                          bind("OnA"), call("Forward", slot("D"), dict(Token="EX_True")),
                          bind("OnB"), call("Forward", slot("D"), dict(Token="EX_False")),
                          bind("Either"), call("Forward", slot("D"), slot("Unknown"))))
        first = self.expansion("First")["routes"]
        second = self.expansion("Second")["routes"]
        self.assertEqual([r["handler"] for r in first], ["OnA", "Either"])
        self.assertEqual([r["handler"] for r in second], ["OnB", "Either"])
        self.assertEqual(second[0]["binding"]["statement"], 20)
        self.assertEqual([c["site"]["statement"] for c in second[0]["calls"]], [30, 0])
        self.assertEqual(second[1]["control"]["required"][0]["argument"]["name"], "Unknown")
        self.assertTrue(self.expansion("First", "--limit", "1")["truncated"])
        self.assertEqual(self.expansion("First", "--depth", "1")["routes"][0]["stop"], "depth")
        self.assertEqual(self.query("OnB", "--depth", "0")["total"], 1)
        hits = self.query("onb")
        self.assertEqual(hits["logicCoverage"]["subscriptionsWithoutHandler"], 1)
        self.assertEqual({r["kind"] for r in hits["results"]}, {"bind", "unsubscribe"})

    def test_enum_switch_uses_the_matching_caller_and_only_the_engine_comparison(self):
        def choose(name, lib):
            compare = dict(Token="EX_CallMath", Function=dict(
                ObjectName="Class'KismetMathLibrary:NotEqual_ByteByte'", ObjectPath=lib),
                Parameters=[slot("Group"), byte(7)])
            return script(name, [param("Group"), delegate("Event")],
                          dict(Token="EX_LetBool", Variable=slot("Cmp"), Expression=compare),
                          dict(Token="EX_JumpIfNot", BooleanExpression=slot("Cmp"), CodeOffset=30),
                          dict(Token="EX_Return"), event(name + "Selected"))

        self.build(choose("Engine", "/Script/Engine"), choose("Other", "/Script/Other"),
                   script("Caller", [], call("Engine", byte(7), dict(Token="EX_InstanceDelegate", FunctionName="Yes")),
                          bind("No"), call("Engine", byte(2), slot("D")),
                          bind("Maybe"), call("Other", byte(2), slot("D"))))
        self.assertEqual([r["handler"] for r in self.expansion("EngineSelected")["routes"]], ["Yes"])
        self.assertEqual(self.expansion("OtherSelected")["routes"][0]["handler"], "Maybe")

    def test_recursive_and_unassigned_inputs_and_wrong_arity_remain_unresolved(self):
        self.build(script("Forward", [delegate("Event")], event("Changed"), call("Forward", slot("Event"))),
                   script("Caller", [], call("Forward", slot("Unused")), call("Forward")))
        result = self.expansion("Changed")
        self.assertEqual(result["unresolved"], 3)
        self.assertEqual({r["stop"] for r in result["routes"]}, {"cycle", "no-definition", "argument-count"})

    def test_inherited_wrapper_cannot_pair_with_a_shadowed_sink(self):
        self.build(script("Sink", [delegate("Event")], event("BaseChanged")),
                   script("Forward", [delegate("Event")], call("Sink", slot("Event"))),
                   child=(script("Sink", [delegate("Event")], event("ChildChanged")),
                          script("Start", [], bind("Refresh"), call("Forward", slot("D")))))
        self.assertEqual(self.expansion("BaseChanged")["total"], 0)
        self.assertEqual(self.query("Refresh", "--package", "A")["total"], 0)
