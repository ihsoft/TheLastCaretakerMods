"""Cross-build comparisons must not turn reader gaps or mixed graphs into mod changes."""

from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.asset_nav import cli as nav
from tools.asset_nav import compare
from tools.asset_nav.tests.test_logic import function
from tools.asset_nav.tests.test_cli import complete
from tools.voyage_tools.inspection import ExportIssue, PackageInspection


def link(name):
    return dict(ObjectName="Object", ObjectPath=f"/Game/{name}.0")


class CompareTests(unittest.TestCase):
    def setUp(self):
        tmp = nav.REPO / "Tmp/tools/AssetNav"
        tmp.mkdir(parents=True, exist_ok=True)
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory(dir=tmp)))
        self.enterContext(patch.object(nav, "ROOT", self.repo / "catalogs"))
        self.enterContext(patch.object(nav, "REPO", self.repo))
        self.enterContext(patch.object(nav.Game, "open", side_effect=AssertionError("Offline comparison")))
        self.mod = self.repo / "mods/Example/Project/Content"
        self.mod.mkdir(parents=True)

    def build(self, build, packages, reader="reader", limit=None):
        folder = nav.location(build, None)
        folder.mkdir(parents=True)
        source = dict(schema=nav.SCHEMA, steamBuildId=build, engine="UE5.8", strict=True,
                      mapping=f"{build}.usmap", cueCommit=reader)
        with closing(sqlite3.connect(folder / "catalog.sqlite")) as db:
            nav.prepare(db, source, set(packages))
            nav.scan(db, SimpleNamespace(inspect=packages.get), limit=limit)

    def compare(self, *args):
        return nav.query(nav.arguments(["compare", "1", "2", *args]))

    def test_ids_and_object_key_order_are_local_but_values_links_and_calls_are_compared(self):
        def packages(other, value, call, settings):
            return {other: complete(other), "B": complete("B", dict(Properties=settings)),
                    "C": complete("C", dict(Properties=dict(Active=value, Ref=link(other))),
                                  function(dict(Token="EX_VirtualFunction", Function=call)))}
        self.build("1", packages("A", 1, "Old", dict(One=1, Two=2)))
        self.build("2", packages("Z", True, "New", dict(Two=2, One=1.0)))
        (self.mod / "C.uasset").write_bytes(b"")
        result = self.compare("--limit", "1")
        self.assertEqual(result["summary"], dict(added=1, removed=1, changed=1, unchanged=1))
        self.assertTrue(result["truncated"])
        self.assertEqual(result["modReview"]["candidates"][0]["evidence"][0]["kind"], "project-path")
        item, = self.compare("--package", "C")["results"]
        diff = item["differences"]
        self.assertEqual(diff["properties"]["counts"], {"changed": 2})
        self.assertEqual(diff["dependencies"]["examples"][0]["after"]["target"], "/Game/Z")
        self.assertEqual(diff["operations"]["examples"][0]["before"]["target"], "Old")

    def test_missing_header_and_unavailable_script_never_imply_removal(self):
        self.build("1", {"a": complete("A"), "b": complete("B", function()), "c": complete("C")})
        failed = PackageInspection(None, None, {}, (ExportIssue(0, "Error", "Failed"),), 0)
        self.build("2", {"a": failed, "b": complete("B", dict(Type="Function", Name="Update")),
                         "c": complete("C", dict(Properties=dict(Value=2)))}, reader="different")
        result = self.compare()
        self.assertEqual(result["readerChanges"], ["cueCommit"])
        self.assertEqual(result["evidence"], "reader-dependent")
        self.assertEqual(result["summary"], dict(inconclusive=2, changed=1))
        self.assertEqual(result["coverageChanges"], 2)
        self.assertEqual(self.compare("--package", "A")["inconclusive"][0]["after"]["status"], "failed")

    def test_backfilled_parent_label_is_coverage_but_two_known_names_can_differ(self):
        def package(label):
            return complete("A", dict(Name="Fn", Super=dict(ObjectName=label, ObjectPath="/Script/Example")))
        self.build("1", {"a": package(None), "b": complete("B", dict(Super=dict(
            ObjectName="Class'Old'", ObjectPath="/Script/Example")))})
        self.build("2", {"a": package("Function'Parent:Fn'"), "b": complete("B", dict(Super=dict(
            ObjectName="Class'New'", ObjectPath="/Script/Example")))})
        result = self.compare()
        self.assertEqual(result["missingParentNames"], {"before": 1})
        self.assertEqual(result["summary"], {"unchanged": 1, "changed": 1})
        self.assertEqual(result["results"][0]["package"], "/Game/B")

    def test_mod_route_cannot_cross_builds(self):
        (self.mod / "Entry.uasset").write_bytes(b"/Game/Root\0")
        self.build("1", {"r": complete("Root", link("Mid")), "m": complete("Mid"),
                         "t": complete("Target", dict(Properties=dict(Value=1)))})
        self.build("2", {"r": complete("Root"), "m": complete("Mid", link("Target")),
                         "t": complete("Target", dict(Properties=dict(Value=2)))})
        self.assertFalse(self.compare("--package", "Target", "--depth", "2")["modReview"]["candidates"])
        hit, = self.compare("--package", "Mid")["modReview"]["candidates"]
        self.assertEqual(hit["evidence"][0]["path"], ["/Game/Root", "/Game/Mid"])
        self.assertEqual(hit["evidence"][0]["catalog"], "before")

    def test_unfinished_or_mislabeled_catalog_cannot_be_a_baseline(self):
        self.build("1", {"a": complete("A"), "b": complete("B")}, limit=1)
        with self.assertRaisesRegex(ValueError, "Unfinished"):
            self.compare()
        with self.assertRaisesRegex(ValueError, "Expected Steam"):
            with closing(sqlite3.connect(nav.location("1", None) / "catalog.sqlite")) as db:
                compare.Catalog(db, "2", nav.SCHEMA)
