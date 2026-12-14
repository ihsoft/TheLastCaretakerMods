"""Regression checks for static Blueprint evidence and catalog upgrades."""

import sqlite3
import unittest

from tools import asset_kismet, asset_logic, asset_nav
from tools.test_asset_nav import complete
from tools.voyage_tools.inspection import ExportIssue, PackageInspection


def function(*script):
    return dict(Type="Function", Name="Update", ScriptBytecode=list(script))


def field(name):
    return dict(Token="EX_InstanceVariable",
                Variable=dict(Path=[name], ResolvedOwner=dict(ObjectName="Class'Widget'", ObjectPath="/Script/UMG")))


class LogicTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.packages = {"a": complete("A"), "b": complete("B")}
        self.visited = []

    def inspect(self, path):
        self.visited.append(path)
        return self.packages[path]

    def build(self, *exports, schema=asset_nav.SCHEMA):
        self.packages["a"] = complete("A", *exports)
        asset_nav.prepare(self.db, dict(schema=schema), set(self.packages))
        asset_nav.scan(self.db, self)

    def query(self, *args):
        return asset_logic.query(self.db, asset_nav.arguments(list(args)))

    def test_assignment_through_receiver_and_nested_calls(self):
        target = dict(Token="EX_Context", ObjectExpression=field("Panel"), ContextExpression=field("Opacity"))
        call = dict(Token="EX_FinalFunction", Function=dict(ObjectName="Class'Widget:GetRenderOpacity'",
                    ObjectPath="/Script/UMG"), Parameters=[dict(Token="EX_VirtualFunction", Function="FindWidget")])
        self.build(function(dict(Token="EX_Let", StatementIndex=0, Variable=target, Expression=call)))
        self.assertEqual(self.query("reads", "Opacity")["total"], 0)
        self.assertEqual(self.query("writes", "Panel")["total"], 0)
        self.assertEqual(self.query("reads", "Panel")["total"], 1)
        self.assertEqual(self.query("writes", "opacity")["results"][0]["owner"], "Widget")
        self.assertTrue(self.query("calls", "A", "update", "--limit", "1")["truncated"])
        self.assertEqual(self.query("callers", "GetRenderOpacity")["results"][0]["reference"], "/Script/UMG")
        hit, = self.query("callers", "findwidget", "--package", "A")["results"]
        self.assertEqual((hit["owner"], hit["statement"], hit["field"]),
                         (None, 0, "/ScriptBytecode/0/Expression/Parameters/0"))
        self.assertEqual(self.query("callers", "findwidget", "--package", "B")["total"], 0)

    def test_struct_members_and_collection_destinations_exclude_local_slots(self):
        member = dict(Token="EX_StructMemberContext", Property=dict(Path=["Alpha"]), StructExpression=field("Tint"))
        local = dict(Token="EX_LocalVariable", Variable=dict(Property=dict(Name="Scratch")))
        self.build(function(dict(Token="EX_Let", Variable=member, Expression=local),
                            dict(Token="EX_SetArray", AssigningProperty=field("Items"), Elements=[field("Entry")]),
                            dict(Token="EX_StructMemberContext", Property=None, StructExpression=local)))
        hits = self.query("logic", "A", "Update")
        self.assertEqual([(h["kind"], h["target"]) for h in hits["results"]],
                         [("write", "Alpha"), ("write", "Tint"), ("write", "Items"), ("read", "Entry"),
                          ("read", None)])
        self.assertEqual(hits["logicCoverage"]["unnamedByToken"], {"EX_StructMemberContext": 1})

    def test_subscription_keeps_same_slot_across_unrelated_work_and_reuse(self):
        slot = dict(Token="EX_LocalVariable", Variable=dict(Property=dict(Name="Temp")))
        bind = dict(Token="EX_BindDelegate", FunctionName="Refresh", Delegate=slot)
        event = dict(Token="EX_Context", ContextExpression=field("Changed"))
        add = dict(Token="EX_AddMulticastDelegate", Delegate=slot, MulticastDelegate=event)
        other = dict(slot, Variable=dict(Path=["Other"]))
        assign = dict(Token="EX_LetObj", Variable=other, Expression=field("Panel"))
        self.build(function(bind, assign, add, add, bind, dict(add, Delegate=other)),
                   dict(Type="ComponentDelegateBinding", Name="Buttons", Properties=dict(
                       ComponentDelegateBindings=[dict(ComponentPropertyName="Button", DelegatePropertyName="OnClicked",
                                                        FunctionNameToBind="Refresh")])))
        hits = self.query("bindings", "Changed")["results"]
        self.assertEqual([h["handler"] for h in hits], ["Refresh", "Refresh", None])
        self.assertEqual([h["binding"] for h in hits[:2]], ["/ScriptBytecode/0"] * 2)
        declaration, = self.query("bindings", "OnClicked")["results"]
        self.assertEqual((declaration["owner"], declaration["handler"]), ("Button", "Refresh"))
        self.assertEqual(self.query("bindings", "Refresh")["total"], 5)
        self.assertEqual(self.query("callers", "Refresh")["total"], 0)

    def test_binding_stops_at_writes_possible_out_arguments_and_control_flow(self):
        slot = dict(Token="EX_LocalVariable", Variable=dict(Path=["Temp"]))
        bind = dict(Token="EX_BindDelegate", FunctionName="Refresh", Delegate=slot, StatementIndex=0)
        add = dict(Token="EX_AddMulticastDelegate", Delegate=slot, MulticastDelegate=field("Changed"),
                   StatementIndex=30)

        def subscriptions(*script):
            return [op.handler for _, _, _, op in asset_kismet.instructions(script) if op.kind == "subscribe"]

        for barrier in [dict(Token="EX_LetDelegate", Variable=slot), dict(Token="EX_JumpIfNot", CodeOffset=90),
                        dict(Token="EX_Context", ContextExpression=dict(Token="EX_FinalFunction", Parameters=[slot])),
                        dict(Token="EX_Return"), dict(Token="EX_ComputedJump"), dict(Token="EX_Unknown")]:
            with self.subTest(barrier=barrier):
                self.assertEqual(subscriptions(bind, barrier, add), [None])
        for branch in [dict(Token="EX_Jump", CodeOffset=30), dict(Token="EX_PushExecutionFlow", PushingAddress=30),
                       dict(Token="EX_Let", Expression=dict(Token="EX_SkipOffsetConst", Value=30))]:
            self.assertEqual(subscriptions(bind, add, branch), [None])
        self.assertEqual(subscriptions(bind, dict(bind, FunctionName="New"), add), ["New"])
        self.assertEqual(subscriptions(bind, dict(add, Delegate=dict(slot, Token="EX_LocalOutVariable"))), [None])

        stub = dict(Token="EX_LocalFinalFunction", Function=dict(ObjectName="Function'A_C:ExecuteUbergraph_A'",
                    ObjectPath="/Game/A.0"), Parameters=[dict(Token="EX_IntConst", Value=30)])
        self.build(dict(function(bind, add), Name="ExecuteUbergraph_A"), function(stub))
        self.assertIsNone(self.query("bindings", "Changed")["results"][0]["handler"])

    def test_schema_five_revisits_delegates_without_duplicating_other_logic(self):
        self.packages["b"] = complete("B", function(field("Other")))
        slot = dict(Token="EX_LocalVariable", Variable=dict(Path=["Temp"]))
        self.build(function(dict(Token="EX_BindDelegate", FunctionName="Update", Delegate=slot),
                            dict(Token="EX_AddMulticastDelegate", Delegate=slot, MulticastDelegate=field("Changed"))),
                   schema=5)
        self.visited.clear()
        asset_nav.prepare(self.db, dict(schema=asset_nav.SCHEMA), set(self.packages))
        asset_nav.scan(self.db, self)
        self.assertEqual(self.visited, ["a"])
        self.assertEqual(self.query("reads", "Other")["total"], 1)
        self.assertEqual(self.query("bindings", "Changed")["total"], 1)

    def test_upgrade_selects_only_affected_packages_and_retry_replaces_operations(self):
        self.build(function(field("Old")), schema=4)
        with self.db:
            self.db.execute("DROP TABLE scripts")
            self.db.execute("DROP TABLE operations")
        self.visited.clear()
        asset_nav.prepare(self.db, dict(schema=asset_nav.SCHEMA), set(self.packages))
        with self.assertRaisesRegex(ValueError, "unfinished"):
            self.query("reads", "Old")
        self.packages["a"] = PackageInspection("/Game/A", 2, {1: function(field("Old"))},
                                              (ExportIssue(0, "Error", "example"),), 10)
        asset_nav.scan(self.db, self)
        self.assertEqual(self.visited, ["a"])
        self.assertEqual(self.query("reads", "Old")["results"][0]["ordinal"], 1)
        self.packages["a"] = complete("A", dict(Type="Function", Name="Update"))
        asset_nav.scan(self.db, self, retry=True)
        self.assertEqual(self.query("reads", "Old")["total"], 0)
        self.assertEqual(self.query("functions", "A")["results"][0]["state"], "unavailable")
        self.assertEqual(self.query("calls", "A", "Missing")["functions"], [])
