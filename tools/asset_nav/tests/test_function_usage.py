"""Keep calls and effects attached to one implementation and event entry."""

import json
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.asset_nav import behavior, catalog, cli, native, native_fields, queries
from tools.asset_nav.tests.test_calls import blueprint, direct, virtual
from tools.asset_nav.tests.test_cli import complete
from tools.asset_nav.tests.test_logic import field, function


class FunctionUsageTests(unittest.TestCase):
    def build(self, *scripts):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.source = dict(schema=catalog.SCHEMA, cueCommit="reader")
        packages = {"Panel": complete("Panel", blueprint("Panel"), {}, *scripts),
                    "Child": complete("Child", blueprint("Child", "Panel"), {},
                                      dict(function(virtual("Run")), Name="Start"))}
        catalog.prepare(self.db, self.source, set(packages))
        catalog.scan(self.db, SimpleNamespace(inspect=packages.get))
        self.db.executescript("""
            CREATE TABLE class_types(name TEXT COLLATE NOCASE, parent TEXT, cpp TEXT);
            INSERT INTO class_types VALUES ('Base',NULL,'UBase'), ('Other',NULL,'UOther');
            CREATE TABLE class_methods(owner TEXT, name TEXT COLLATE NOCASE,declaration TEXT);
            CREATE TABLE native_entries(owner TEXT,name TEXT,evidence TEXT);
            CREATE TABLE native_sites(callback TEXT,event TEXT,evidence TEXT);
        """)
        for owner in ("Base", "Other"):
            declaration = dict(owner=owner, name="Run", native=True, access="private", blueprintCallable=False)
            self.db.execute("INSERT INTO class_methods VALUES (?,?,?)", (owner, "Run", json.dumps(declaration)))
        self.report = dict(status="indexed", behavior=dict(status="indexed", version=behavior.VERSION, scans={}))

    def query(self, command):
        with patch.object(native, "checked_report", return_value=self.report):
            args = cli.arguments(["function-usage", *command.split()])
            return queries._query(self.db, args, SimpleNamespace(steam_build_id="1"), self.source)

    def test_inherited_native_target_checks_owner_and_address_before_limiting(self):
        def call(owner):
            return dict(Token="EX_FinalFunction", Function=dict(
                ObjectName=f"Class'{owner}:Run'", ObjectPath="/Script/Test"))

        self.build(function(call("Other"), call("Base"), call("Base")))
        hits = [dict(owner=owner, name="Run", callRva=i, targetRva=addr)
                for i, (owner, addr) in enumerate([("Other", "A"), ("Base", "B"), ("Base", "A")])]
        self.db.executemany("INSERT INTO native_entries VALUES (?,?,?)", [
            ("Base", "Run", json.dumps(dict(scan="range", targetRva="A", callMatches=[]))),
            ("Base", "Load", json.dumps(dict(scan="partial", targetRva="C", callMatches=hits)))])
        self.db.execute("""INSERT INTO native_sites VALUES ('Other',NULL,'{"functionRva":"A","operation":"add"}')""")
        native_fields.store(self.db, {}, [
            ("Base", "Run", dict(field=dict(owner="Base", name="Count"), access=a)) for a in ("read", "read-write")])
        row = self.query("Child run --limit 1")
        self.assertFalse(row["declarations"][0]["blueprintCallable"])
        self.assertEqual(row["sameNameDeclarations"]["results"][0]["owner"], "Other")
        self.assertEqual(row["blueprintCallers"]["total"], 2)
        self.assertTrue(row["blueprintCallers"]["truncated"])
        body = row["native"]
        self.assertEqual(body["callers"]["results"], [dict(owner="Base", name="Load", scan="partial", callRva=2)])
        self.assertEqual(body["writes"]["results"][0]["access"], "read-write")
        self.assertEqual(body["delegateOperations"]["total"], 1)
        self.db.execute("""UPDATE native_entries SET evidence='{"scan":"shared-target","targetRva":"A"}'
                           WHERE name='Run'""")
        shared = self.query("Base Run")["native"]
        for key in ("callers", "calls", "delegateOperations"):
            self.assertIsNone(shared[key])

    def test_blueprint_override_preserves_base_declaration_without_merging_bodies(self):
        self.build(dict(function(virtual("Start")), Name="Run"),
                   function(direct("Panel", "Run", 2), direct("Panel", "Run", 99)))
        row = self.query("Child Run")
        self.assertEqual(row["declarations"][0]["owner"], "Base")
        self.assertEqual(row["native"]["status"], "blueprint-implementation")
        self.assertEqual(row["blueprint"]["receiverPackage"], "/Game/Child")
        self.assertEqual(row["blueprint"]["calls"]["results"][0]["target"]["package"], "/Game/Child")
        self.assertEqual(row["blueprintCallers"]["total"], 2)
        self.assertEqual(row["skippedCallers"], {"unmatched-reference": 1})
        base = self.query("Base Run")
        self.assertEqual(base["native"]["status"], "no-dispatch")
        self.assertEqual(base["sameNameBlueprints"]["results"][0]["package"], "/Game/Panel")
        self.assertEqual(base["blueprintCallers"]["total"], 0)
        self.assertEqual(row["sameNameBlueprints"]["total"], 0)
        self.report = dict(status="mapping-only", reason="missing image")
        self.assertEqual(self.query("Child Run")["blueprintCallers"]["total"], 2)
        self.assertEqual(self.query("Base Run")["status"], "no-declaration")
        self.assertEqual(self.query("Base Run")["native"]["reason"], "missing image")

    def test_ambiguous_exports_do_not_fall_back_to_a_registered_base(self):
        self.build(dict(function(), Name="Run"), dict(function(), Name="Run"))
        row = self.query("Child Run")
        self.assertEqual(row["status"], "ambiguous")
        self.assertEqual(row["sameNameBlueprints"]["total"], 2)
        self.assertNotIn("native", row)

    def test_entry_filters_incoming_calls_outgoing_calls_and_writes_together(self):
        name = "ExecuteUbergraph_Panel"

        def event(label, entry):
            return dict(function(direct("Panel", name, 2, dict(Token="EX_IntConst", Value=entry))), Name=label)

        body = [dict(Token="EX_ComputedJump", CodeOffsetExpression=dict(
                    Token="EX_LocalVariable", Variable=dict(Path=["EntryPoint"]))),
                dict(Token="EX_Let", Variable=field("Count"), Expression=dict(Token="EX_IntConst", Value=1)),
                virtual("First"), dict(Token="EX_Return"), virtual("Second"), dict(Token="EX_Return")]
        self.build(dict(function(*(dict(n, StatementIndex=i) for i, n in enumerate(body))), Name=name),
                   event("Open", 1), event("Close", 4))
        with self.assertRaisesRegex(ValueError, "entry"):
            self.query("Panel " + name)
        row = self.query("Panel " + name + " --entry 4")
        caller, = row["blueprintCallers"]["results"]
        self.assertEqual(caller["source"]["function"], "Close")
        self.assertEqual(row["skippedCallers"], {"other-entry": 1})
        self.assertEqual(row["blueprint"]["writes"]["total"], 0)
        self.assertEqual(row["blueprint"]["calls"]["results"][0]["target"]["function"], "Second")
        self.assertEqual(self.query("Panel " + name + " --entry 1")["blueprint"]["writes"]["total"], 1)
