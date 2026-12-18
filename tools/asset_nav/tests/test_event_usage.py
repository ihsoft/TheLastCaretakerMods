"""Event identity, forwarded handlers and independent Blueprint/native coverage."""

import json
import sqlite3
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.asset_nav import behavior, catalog, cli, native, queries
from tools.asset_nav.tests.test_arguments import script, slot
from tools.asset_nav.tests.test_blueprint_delegates import bind, call, delegate, event
from tools.asset_nav.tests.test_calls import blueprint
from tools.asset_nav.tests.test_cli import complete
from tools.asset_nav.tests.test_logic import field


def listen(handler, remove=False):
    return dict(event("Changed", remove), Delegate=dict(Token="EX_InstanceDelegate", FunctionName=handler))


class EventUsageTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.source = dict(schema=catalog.SCHEMA, cueCommit="reader", modOwners={"/game/z": "Mod"})
        self.report = dict(status="indexed", behavior=dict(status="indexed", version=behavior.VERSION),
                           objectFields=2)
        declarations = [dict(ComponentPropertyName=prop, DelegatePropertyName="Changed", FunctionNameToBind=prop)
                        for prop in ("Panel", "Foreign", "Unknown")]
        packages = {
            "A": complete("A", blueprint("A"), {},
                          script("Init", [], listen("Stock"), bind("Changed"),
                                 dict(Token="EX_ClearMulticastDelegate", DelegateToClear=field("Changed")),
                                 dict(Token="EX_CallMulticastDelegate", Delegate=field("Changed"))),
                          dict(Type="ComponentDelegateBinding", Properties=dict(ComponentDelegateBindings=declarations))),
            "Z": complete("Z", blueprint("Z"), {},
                          script("Wrapper", [delegate("Event")], event("Changed")),
                          script("Caller", [], bind("Refresh"), call("Wrapper", slot("D")), listen("Refresh", True)))}
        catalog.prepare(self.db, self.source, set(packages))
        catalog.scan(self.db, SimpleNamespace(inspect=packages.get))
        self.db.executescript("""
            CREATE TABLE class_types(name TEXT COLLATE NOCASE, parent TEXT, cpp TEXT);
            INSERT INTO class_types VALUES ('Base',NULL,'UBase'), ('Widget',NULL,'UWidget'),
                ('Child','Widget','UChild'), ('Other',NULL,'UOther');
            CREATE TABLE class_fields(owner TEXT,name TEXT COLLATE NOCASE,type TEXT,slot INTEGER,extent INTEGER);
            INSERT INTO class_fields VALUES ('Widget','Changed','MulticastDelegate',1,1),
                ('Other','Changed','MulticastDelegate',1,1), ('Base','Panel','Object',1,1),
                ('Base','Foreign','Object',2,1), ('Widget','Count','Int',2,1);
            CREATE TABLE class_targets(owner TEXT,name TEXT,kind TEXT,target TEXT);
            INSERT INTO class_targets VALUES ('Base','Panel','Object','Child'),('Base','Foreign','Object','Other');
            CREATE TABLE native_sites(callback TEXT,event TEXT COLLATE NOCASE,evidence TEXT);
            CREATE TABLE native_entries(owner TEXT,name TEXT,evidence TEXT);
            CREATE TABLE class_methods(owner TEXT,name TEXT,declaration TEXT);
        """)

    def query(self, command):
        args = cli.arguments(["event-usage", *command.split()])
        with patch.object(native, "checked_report", return_value=self.report):
            return queries._query(self.db, args, SimpleNamespace(steam_build_id="1"), self.source)

    def test_project_precedes_stock_and_forwarding_keeps_the_actual_handler(self):
        row = self.query("Child changed --limit 1")
        self.assertEqual(row["declaration"]["owner"], "Widget")
        self.assertEqual(row["sameNameDeclarations"]["results"][0]["owner"], "Other")
        bp = row["blueprint"]
        self.assertEqual([bp[k]["total"] for k in ("subscribe", "unsubscribe", "clear", "broadcast")], [2, 1, 1, 1])
        group = bp["subscribe"]
        self.assertTrue(group["truncated"])
        self.assertEqual(group["selectedTotal"], 1)
        site, = group["results"]
        self.assertEqual(site["package"], "/Game/Z")
        self.assertEqual(site["propagation"]["routes"][0]["handler"], "Refresh")
        self.assertEqual(bp["unsubscribe"]["results"][0]["handler"], "Refresh")
        self.assertEqual(bp["componentBindings"]["results"][0]["componentProperty"], "Panel")
        self.assertEqual(bp["componentBindings"]["total"], 1)
        self.assertEqual(bp["unresolved"]["results"][0]["componentProperty"], "Unknown")
        self.assertEqual(self.query("Other Changed")["blueprint"]["subscribe"]["total"], 0)

    def test_native_event_owner_is_independent_of_callback_and_hint(self):
        direct = dict(eventOwner="Widget", event="Changed")
        rows = [dict(eventOwner="Other", event="Changed"), dict(eventOwner="Other", event="Different"),
                dict(**direct, functionRva="0x10", immediateCall=dict(owner="Handler")),
                dict(**direct, operation="remove"), dict(eventCandidate=direct),
                dict(counterpartHint=direct, operation="remove")]
        self.db.executemany("INSERT INTO native_sites VALUES ('Changed',?,?)",
                            [(s.get("event"), json.dumps(dict({"operation": "addUnique"}, **s))) for s in rows])
        row = self.query("Child Changed --package Z --depth 0 --limit 1")
        self.assertNotIn("propagation", row["blueprint"]["subscribe"]["results"][0])
        self.assertEqual(row["blueprint"]["subscribe"]["total"], 1)
        self.assertEqual(row["activeSubscription"], "unknown")
        body = row["native"]
        for group in ("subscribe", "unsubscribe", "candidates", "counterpartHints"):
            self.assertEqual(body[group]["total"], 1)
            self.assertFalse(body[group]["truncated"])
        self.assertEqual(body["subscribe"]["results"][0]["callbackMatch"], "same-receiver-call")
        self.assertEqual(body["functionContexts"]["0x10"]["match"], "unmatched")

    def test_missing_native_data_does_not_hide_blueprint_or_invent_an_event(self):
        self.report = dict(status="mapping-only", reason="no image")
        self.db.execute("DROP TABLE native_sites")
        row = self.query("Widget Changed")
        self.assertEqual(row["native"], dict(status="unavailable", reason="no image"))
        self.assertEqual(row["blueprint"]["subscribe"]["total"], 2)
        self.assertEqual(self.query("Widget Count")["status"], "not-multicast")
        self.assertEqual(self.query("Widget Refresh")["status"], "no-declaration")
        self.db.execute("INSERT INTO class_fields VALUES ('Child','Changed','MulticastDelegate',3,1)")
        self.assertEqual(self.query("Child Changed")["status"], "ambiguous")
