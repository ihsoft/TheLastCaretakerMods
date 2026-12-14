"""Guard parameter order, receiver identity and local value boundaries in Blueprint queries."""

import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import asset_arguments, asset_nav
from tools.test_asset_calls import blueprint, direct, virtual
from tools.test_asset_logic import function
from tools.test_asset_nav import complete


def slot(name, out=False):
    return dict(Token="EX_LocalOutVariable" if out else "EX_LocalVariable", Variable=dict(Path=[name]))


def param(name, *flags):
    return dict(Name=name, Type="IntProperty", PropertyFlags=" | ".join(("Parm", *flags)))


def assign(lhs, rhs):
    return dict(Token="EX_Let", Variable=lhs, Expression=rhs)


def script(name, params, *nodes):
    return dict(function(*(dict(n, StatementIndex=i*10) for i, n in enumerate(nodes))),
                Name=name, ChildProperties=params)


class ArgumentTests(unittest.TestCase):
    def build(self, *nodes, schema=asset_nav.SCHEMA):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("CREATE TABLE class_types(name TEXT, parent TEXT, cpp TEXT)")
        self.packages = {
            "Parent": complete("Parent", blueprint("Parent"), {},
                script("Compute", [param("Input"), param("ReturnValue", "OutParm", "ReturnParm"),
                                   param("Result", "OutParm")],
                       assign(slot("Result", True), slot("Input")),
                       assign(slot("ReturnValue", True), dict(Token="EX_IntConst", Value=3)),
                       dict(Token="EX_Return", Expression=slot("ReturnValue", True)))),
            "Child": complete("Child", blueprint("Child", "Parent"), {}, *nodes),
            "Other": complete("Other", blueprint("Other"), {}, script("Compute", []),
                              script("Start", [], virtual("Compute")))}
        asset_nav.prepare(self.db, dict(schema=schema), set(self.packages))
        asset_nav.scan(self.db, SimpleNamespace(inspect=self.packages.get))

    def query(self, text):
        with patch.object(asset_arguments.asset_native, "checked_report", return_value=dict(status="mapping-only")):
            return asset_arguments.query(self.db, asset_nav.arguments(text.split()), None, None)

    def test_nested_checks_and_reaching_writes_at_join(self):
        def check(name, target):
            return dict(Token="EX_JumpIfNot", BooleanExpression=slot(name), CodeOffset=target)

        def write(n):
            return assign(slot("Result", True), dict(Token="EX_IntConst", Value=n))

        end = dict(Token="EX_Jump", CodeOffset=80)
        self.build(script("Choose", [param("A"), param("B"), param("Result", "OutParm")],
                          write(99), check("A", 50), check("B", 70), write(1), end,
                          write(2), end, write(3), dict(Token="EX_Return")))
        flow = self.query("flow Child Choose")
        self.assertEqual(flow["results"][0]["successors"],
                         [dict(statement=50, when=False), dict(statement=20, when=True)])
        result = self.query("origins Child Choose Result --at 80")
        self.assertEqual(result["stops"], [])
        self.assertEqual(result["control"]["required"], [])
        self.assertEqual([(r["value"]["value"], [(c["value"]["name"], c["when"])
                                                for c in r["control"]["required"]]) for r in result["results"]],
                         [(1, [("A", True), ("B", True)]), (2, [("A", False)]),
                          (3, [("A", True), ("B", False)])])
        self.assertTrue(self.query("flow Child Choose --limit 1")["truncated"])
        with self.assertRaisesRegex(ValueError, "offset"):
            self.query("flow Child Choose --at 9")

    def test_loop_includes_initial_and_previous_iteration_without_requiring_the_body(self):
        self.build(script("Loop", [param("Next")],
                          assign(slot("N"), dict(Token="EX_IntZero")),
                          dict(Token="EX_JumpIfNot", BooleanExpression=slot("Next"), CodeOffset=40),
                          assign(slot("N"), dict(Token="EX_IntOne")),
                          dict(Token="EX_Jump", CodeOffset=10), dict(Token="EX_Return")))
        result = self.query("origins Child Loop N --at 40")
        self.assertEqual([r["statement"] for r in result["results"]], [0, 20])
        guard, = result["control"]["required"]
        self.assertEqual((guard["statement"], guard["when"]), (10, False))
        self.assertEqual(self.query("flow Child Loop --at 10")["control"]["required"], [])

    def test_event_continuations_do_not_cross_even_when_the_same_statement_pops_both(self):
        def stub(name, offset):
            return script(name, [], direct("Child", "ExecuteUbergraph_Child", 2, dict(Token="EX_IntConst", Value=offset)))

        jump = dict(Token="EX_Jump", CodeOffset=70)
        self.build(script("ExecuteUbergraph_Child", [param("EntryPoint")],
                          dict(Token="EX_ComputedJump", CodeOffsetExpression=slot("EntryPoint")),
                          dict(Token="EX_PushExecutionFlow", PushingAddress=80),
                          assign(slot("T"), dict(Token="EX_IntZero")), jump,
                          dict(Token="EX_PushExecutionFlow", PushingAddress=90),
                          assign(slot("T"), dict(Token="EX_IntOne")), jump,
                          dict(Token="EX_PopExecutionFlow"), dict(Token="EX_Return"), dict(Token="EX_Return")),
                   stub("First", 10), stub("Second", 40))
        cmd = "origins Child ExecuteUbergraph_Child T"
        with self.assertRaisesRegex(ValueError, "--entry"):
            self.query(cmd + " --at 70")
        self.assertEqual([r["control"]["entry"] for r in self.query(cmd)["results"]], [10, 40])
        self.assertEqual(self.query(cmd + " --at 90 --entry 10")["stops"], ["unreachable"])
        self.assertEqual(self.query(cmd + " --at 90 --entry 40")["results"][0]["statement"], 50)

    def test_unknown_transfer_prevents_claims_about_reaching_writes(self):
        self.build(script("Broken", [], assign(slot("N"), dict(Token="EX_IntZero")),
                          dict(Token="EX_Jump", CodeOffset=999), dict(Token="EX_Return")))
        result = self.query("origins Child Broken N --at 20")
        self.assertEqual(result["stops"], ["invalid-transfer"])
        self.assertNotIn("required", result["control"])
        self.assertEqual(result["results"], [])

    def test_latent_callback_must_target_this_graph_on_self(self):
        graph = "ExecuteUbergraph_Child"

        def resume(name, offset):
            return dict(Token="EX_StructConst", Struct=dict(ObjectName="Class'LatentActionInfo'",
                                                           ObjectPath="/Script/Engine"),
                        Properties=[dict(Token="EX_SkipOffsetConst", Value=offset), dict(Token="EX_IntConst", Value=1),
                                    dict(Token="EX_NameConst", Value=name), dict(Token="EX_Self")])

        self.build(script(graph, [param("EntryPoint")],
                          dict(Token="EX_ComputedJump", CodeOffsetExpression=slot("EntryPoint")),
                          dict(virtual("Delay"), Parameters=[resume(graph, 30), resume("Other", 40)]),
                          dict(Token="EX_Jump", CodeOffset=50),
                          assign(slot("T"), dict(Token="EX_IntOne")),
                          assign(slot("T"), dict(Token="EX_IntZero")),
                          assign(slot("T"), dict(Token="EX_IntOne"))),
                   script("Start", [], direct("Child", graph, 2, dict(Token="EX_IntConst", Value=10))))
        first, second, shared = self.query("origins Child ExecuteUbergraph_Child T")["results"]
        self.assertEqual(first["control"]["resumeSites"], [10])
        self.assertEqual(second["control"]["entry"], 30)
        self.assertEqual(shared["control"], dict(entries=[10, 30], gaps=["multiple-entries"], resumeEntries=[30]))

    def test_single_prior_write_crosses_a_join_but_a_bypass_leaves_uncertainty(self):
        call = dict(virtual("Compute"), Parameters=[slot("N"), slot("Out")])
        check = dict(Token="EX_JumpIfNot", BooleanExpression=slot("Test"), CodeOffset=20)
        write = assign(slot("N"), dict(Token="EX_IntOne"))
        self.build(script("Defined", [param("Test")], write, dict(check, CodeOffset=30),
                          assign(slot("Other"), dict(Token="EX_IntZero")), call),
                   script("Bypass", [param("Test")], check, write, call))
        rows = self.query("origins Parent Compute Input")["results"]
        values = {r["caller"]["function"]: r["arguments"]["Input"]["value"] for r in rows}
        self.assertEqual(values["Defined"]["source"]["statement"], 0)
        self.assertEqual(values["Bypass"]["candidates"], [10])
        self.assertEqual(values["Bypass"]["gaps"], ["no-definition"])

    def test_return_is_not_an_operand_and_unrelated_override_is_skipped(self):
        call = dict(virtual("Compute"), Parameters=[slot("Temp"), slot("Out")])
        self.build(script("Start", [], assign(slot("Temp"), dict(Token="EX_IntConst", Value=7)),
                          assign(slot("Ret"), call)))
        result = self.query("arguments Parent Compute")
        self.assertEqual(result["skipped"], {"other-implementation": 1})
        row, = result["results"]
        args = row["arguments"]
        self.assertEqual(row["match"], "inherited-virtual")
        self.assertEqual(args["Input"]["value"]["source"]["value"]["value"], 7)
        self.assertEqual(args["Result"]["destination"]["name"], "Out")
        self.assertEqual(args["ReturnValue"]["destination"]["name"], "Ret")
        out, = self.query("origins Child Start Out")["results"]
        self.assertEqual(out["output"], "Result")
        self.assertEqual(out["value"]["implementation"]["package"], "/Game/Parent")
        ret, = self.query("origins Parent Compute ReturnValue")["results"]
        self.assertEqual(ret["value"]["value"], 3)

    def test_branch_entry_unknown_write_and_wrong_arity_do_not_invent_sources(self):
        call = dict(virtual("Compute"), Parameters=[slot("Temp"), slot("Out")])
        write = assign(slot("Temp"), dict(Token="EX_IntConst", Value=1))
        self.build(script("Branch", [], dict(Token="EX_JumpIfNot", CodeOffset=20), write, call),
                   script("Alias", [], write, dict(virtual("Unknown"), Parameters=[slot("Temp")]), call),
                   script("Wrong", [], dict(virtual("Compute"), Parameters=[slot("Temp")])))
        result = self.query("origins Parent Compute Input --caller-package Child")
        by_name = {r["caller"]["function"]: r for r in result["results"]}
        self.assertEqual(by_name["Branch"]["arguments"]["Input"]["value"]["stop"], "entry-or-join")
        self.assertEqual(by_name["Alias"]["arguments"]["Input"]["value"]["stop"], "possible-write")
        self.assertEqual(by_name["Wrong"]["stop"], "argument-count")

    def test_const_out_reference_is_input_and_mutable_reference_is_bidirectional(self):
        self.build(script("Handle", [param("Event", "ReferenceParm", "ConstParm", "OutParm"),
                                     param("Value", "ReferenceParm", "OutParm")]),
                   script("Start", [], dict(Token="EX_BindDelegate", FunctionName="OnUpdate", Delegate=slot("D")),
                          dict(virtual("Handle"), Parameters=[slot("D"), slot("Counter")])))
        args = self.query("arguments Child Handle")["results"][0]["arguments"]
        self.assertEqual(args["Event"]["value"]["source"]["value"]["name"], "OnUpdate")
        self.assertNotIn("destination", args["Event"])
        self.assertEqual(args["Value"]["direction"], "inout")
        self.assertEqual(args["Value"]["destination"]["name"], "Counter")

    def test_schema_eight_upgrade_and_retry_remove_obsolete_bodies(self):
        self.build(script("Start", [], virtual("Compute")), schema=8)
        with self.db:
            self.db.execute("DROP TABLE function_data")
        asset_nav.prepare(self.db, dict(schema=asset_nav.SCHEMA), set(self.packages))
        reader = SimpleNamespace(inspect=self.packages.get)
        self.assertEqual(asset_nav.scan(self.db, reader)[0], 3)
        self.packages["Child"] = complete("Child", blueprint("Child", "Parent"), {})
        self.db.execute("UPDATE packages SET status='partial' WHERE path='Child'")
        asset_nav.scan(self.db, reader, retry=True)
        self.assertEqual(self.query("arguments Parent Compute")["total"], 0)
        self.assertEqual(self.db.execute("SELECT count(*) FROM function_data").fetchone()[0], 3)
