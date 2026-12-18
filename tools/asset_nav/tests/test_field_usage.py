"""Field identity across native code, Blueprint exports and mod-only classes."""

import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.asset_nav import behavior, catalog, cli, native, native_fields, queries
from tools.asset_nav.tests.test_cli import complete


class FieldUsageTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.source = dict(schema=catalog.SCHEMA, cueCommit="reader")
        catalog.prepare(self.db, self.source, {"Panel"})
        catalog.scan(self.db, self)
        self.db.executescript("""
            CREATE TABLE class_types(name TEXT COLLATE NOCASE, parent TEXT, cpp TEXT);
            INSERT INTO class_types VALUES ('Widget',NULL,'UWidget'), ('Other',NULL,'UOther');
            CREATE TABLE class_fields(owner TEXT,name TEXT COLLATE NOCASE,type TEXT,slot INTEGER,extent INTEGER);
            INSERT INTO class_fields VALUES ('Widget','Count','Int',1,1), ('Other','Count','Int',2,1);
            CREATE TABLE class_methods(owner TEXT,name TEXT,declaration TEXT);
            INSERT INTO class_methods VALUES
                ('Widget','Change','{"access":"public","blueprintCallable":true}'),
                ('Widget','Reset','{"access":"private","blueprintCallable":false}');
        """)
        self.report = dict(status="indexed", behavior=dict(status="indexed", version=behavior.VERSION, fieldScans={}))
        layout = {("Widget", "Count"): dict(owner="Widget", name="Count")}
        native_fields.store(self.db, layout, [
            ("Widget", "Change", dict(field=layout["Widget", "Count"], access="write")),
            ("Widget", "Change", dict(field=layout["Widget", "Count"], access="write")),
            ("Widget", "Reset", dict(field=layout["Widget", "Count"], access="read-write"))])

    def inspect(self, path):
        return complete(path, dict(Name="Panel_C", ClassDefaultObject=dict(ObjectPath="/Game/Panel.1"),
                                   SuperStruct=dict(ObjectPath="/Script/Test", ObjectName="Class'Widget'")),
                        dict(Name="Update", Type="Function", ScriptBytecode=[]))

    def site(self, kind, owner, ref, name="Count", token="EX_InstanceVariable"):
        self.db.execute("""INSERT INTO operations(object_id,statement,field,token,kind,target,owner,reference)
            SELECT id,0,'/Variable',?,?,?,?,? FROM objects WHERE name='Update'""", (token, kind, name, owner, ref))

    def query(self, *args):
        with patch.object(native, "checked_report", return_value=self.report):
            args = cli.arguments(["field-usage", *args])
            return queries._query(self.db, args, SimpleNamespace(steam_build_id="1"), self.source)

    def test_independent_limits_and_exact_callers_for_all_writers(self):
        self.site("read", "Other", "/Script/Test")
        self.site("read", "Widget", "/Script/Test", token="EX_StructMemberContext")
        self.site("write", None, None)
        self.site("read", "Widget", "/Script/Test")
        self.site("call", "Other", "/Script/Test", "Change", "EX_FinalFunction")
        self.site("call", "Widget", "/Game/Widget.0", "Reset", "EX_FinalFunction")
        self.site("call", "Widget", "/Script/Test", "Change", "EX_FinalFunction")
        self.site("call", "Widget", "/Script/Test", "Reset", "EX_FinalFunction")
        row = self.query("Panel", "count", "--limit", "1")
        self.assertEqual(row["declaration"]["owner"], "Widget")
        self.assertEqual(row["sameNameDeclarations"]["results"][0]["owner"], "Other")
        self.assertEqual(row["blueprint"]["reads"]["total"], 1)
        self.assertEqual(row["blueprint"]["writes"]["total"], 0)
        self.assertEqual(row["blueprint"]["unresolved"]["total"], 1)
        self.assertEqual(row["native"]["writes"]["total"], 3)
        self.assertEqual(row["native"]["reads"]["total"], 1)
        callers = row["native"]["writerCallers"]
        self.assertEqual((callers["total"], len(callers["results"]), callers["truncated"]), (2, 1, True))

    def test_unmapped_project_owner_requires_the_actual_export(self):
        self.site("read", "Panel_C", "/Game/Other.0", "Local")
        self.site("read", "Panel_C", "/Game/Panel.2", "Local")
        self.assertEqual(self.query("Panel", "Local")["status"], "no-declaration")
        self.site("read", "Panel_C", "/Game/Panel.0", "Local")
        row = self.query("Panel", "Local")
        self.assertEqual(row["status"], "observed")
        self.assertNotIn("declaration", row)
        self.assertEqual(row["blueprint"]["reads"]["total"], 1)
        self.site("write", "Panel_C", "/Game/Panel.0")
        self.assertEqual(self.query("Panel", "Count")["status"], "ambiguous")

    def test_mapping_only_keeps_blueprint_evidence_and_rejects_cross_owner_matches(self):
        self.report = dict(status="mapping-only", reason="no image")
        self.site("read", "Widget", "/Script/Test")
        self.site("read", "Widget", "/Game/Widget.0")
        row = self.query("Widget", "Count")
        self.assertEqual(row["native"], dict(status="unavailable", reason="no image"))
        self.assertEqual(row["blueprint"]["reads"]["total"], 1)
