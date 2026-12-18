"""Cross-build comparisons must not turn reader gaps or mixed graphs into mod changes."""

from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.asset_nav import catalog, cli as nav
from tools.asset_nav import compare, schemas
from tools.asset_nav.tests.test_logic import function
from tools.asset_nav.tests.test_cli import complete
from tools.voyage_tools.inspection import ExportIssue, PackageInspection
from tools.voyage_tools.reflection import Mappings, Properties, Property, PropertyType, Schema


def link(name):
    return dict(ObjectName="Object", ObjectPath=f"/Game/{name}.0")


def mapping(new):
    integer = PropertyType("Int")
    nested = PropertyType("Map", arguments=(integer, PropertyType("Array", arguments=(
        PropertyType("Struct", "Variation"),))))
    fields = [Property("Meshes", integer, int(new), 2)]
    if new:
        fields.append(Property("First", integer, 0, 1))
    types = [
        Schema("Variation", None, Properties(fields), 2 + int(new)),
        Schema("Parent", None, Properties([Property("Drops", nested, 0, 1)]), 1),
        Schema("Child", "Parent", Properties([]), 3),
    ]
    return Mappings({s.name: s for s in types}, {})


class CompareTests(unittest.TestCase):
    def setUp(self):
        tmp = catalog.REPO / "Tmp/tools/AssetNav"
        tmp.mkdir(parents=True, exist_ok=True)
        self.repo = Path(self.enterContext(tempfile.TemporaryDirectory(dir=tmp)))
        self.enterContext(patch.object(catalog, "ROOT", self.repo / "catalogs"))
        self.enterContext(patch.object(catalog, "REPO", self.repo))
        self.enterContext(patch.object(catalog.Game, "open", side_effect=AssertionError("Offline comparison")))
        self.mod = self.repo / "mods/Example/Project/Content"
        self.mod.mkdir(parents=True)

    def build(self, build, packages, reader="reader", limit=None):
        folder = catalog.location(build, None)
        folder.mkdir(parents=True)
        source = dict(schema=catalog.SCHEMA, steamBuildId=build, engine="UE5.8", strict=True,
                      mapping=f"{build}.usmap", cueCommit=reader)
        with closing(sqlite3.connect(folder / "catalog.sqlite")) as db:
            catalog.prepare(db, source, set(packages))
            catalog.scan(db, SimpleNamespace(inspect=packages.get), limit=limit)

    def compare(self, *args):
        return nav.query(nav.arguments(["compare", "1", "2", *args]))

    def reviewed(self):
        self.enterContext(patch.object(schemas, "REPO", self.repo))
        self.enterContext(patch.object(schemas, "mappings", side_effect=lambda b: self.repo / f"{b}.usmap"))
        self.enterContext(patch.object(Mappings, "read", side_effect=lambda p: mapping(p.stem == "2")))

    def test_eatr_flags_do_not_create_layout_changes_or_affected_users(self):
        def widget(flags, *, parent="Base", slots=7, index=5, size=1, kind="Int"):
            padding = SimpleNamespace(name="SlotPadding", type=PropertyType("Struct", "Margin"),
                                      index=4, array_size=1, flags=flags)
            value = Property("Value", PropertyType(kind), index, size)
            return Schema("Widget", parent, Properties([padding, value]), slots)

        def types(owner, struct_flags):
            margin = SimpleNamespace(name="Margin", parent=None, slots=0, properties=Properties([]),
                                     flags=struct_flags)
            child = Schema("Child", "Widget", Properties([]), 0)
            return Mappings({"Child": child, "Widget": owner, "Margin": margin}, {})

        left = types(widget(0x201), 0x8000)
        for flags, struct_flags in ((0x1, 0x8000), (0x201, 0), (None, None)):
            with self.subTest(flags=flags, struct_flags=struct_flags):
                right = types(widget(flags), struct_flags)
                diff = schemas.Comparison(left, right)
                self.assertEqual(diff.changes, {})
                self.assertFalse(diff.before.paths("Child"))
                self.assertFalse(diff.after.paths("Child"))
                selected = schemas.Comparison(left, right, "Widget")
                self.assertEqual(selected.report(1)["summary"], {"unchanged": 1})
                self.assertTrue(selected.after.paths("Child"))

        for edit, fields in ((dict(index=6), ["shifted"]), (dict(size=2), ["changed"]),
                             (dict(kind="Float"), ["changed"]), (dict(parent="Other"), []),
                             (dict(slots=8), [])):
            with self.subTest(edit=edit):
                right = types(widget(None, **edit), None)
                diff = schemas.Comparison(left, right)
                self.assertEqual([f["change"] for f in diff.changes["Widget"]["fields"]], fields)
                self.assertTrue(diff.after.paths("Child"))

    def test_nested_schema_shift_is_visible_even_when_package_evidence_is_equal(self):
        self.reviewed()
        for build in ("1", "2"):
            self.build(build, {"a": complete("A", dict(Type="Child", Properties={"Drops": [1]}),
                                             dict(Type="Child"), dict(Type="Missing"))})
        result = self.compare("--package", "A")
        self.assertEqual(result["summary"], {"unchanged": 1})
        stock = result["compatibility"]["schemas"]["stock"]
        self.assertEqual(stock["before"]["unmapped"], 1)
        example, = stock["after"]["examples"]
        self.assertEqual(example["ordinal"], 0)
        self.assertEqual(example["routes"][0]["path"], ["Child", "Parent", "Parent.Drops", "Variation"])
        report = nav.query(nav.arguments("schema-diff 1 2 --type Variation --users".split()))
        self.assertEqual(report["users"]["before"]["exports"], 1)
        added, shifted = report["results"][0]["fields"]
        self.assertEqual((added["change"], shifted["change"]), ("added", "shifted"))
        self.assertEqual(shifted["after"], dict(slot=1, extent=2, type="Int"))

    def test_schema_only_requires_no_catalog_and_offsets_include_gaps(self):
        self.reviewed()
        report = nav.query(nav.arguments("schema-diff 1 2 --type Child".split()))
        self.assertEqual(report["summary"], {"unchanged": 1})
        self.assertEqual(report["lineage"]["before"][1]["offset"], 3)
        reverse = nav.query(nav.arguments("schema-diff 2 1 --limit 1".split()))
        self.assertTrue(reverse["results"][0]["truncated"])
        self.assertEqual(reverse["results"][0]["fields"][0]["after"]["slot"], 0)
        with self.assertRaisesRegex(ValueError, "Unknown USMAP"):
            nav.query(nav.arguments("schema-diff 1 2 --type Unknown".split()))

    def test_schema_paths_never_splice_versions_or_loop(self):
        left, right = mapping(False), mapping(True)
        left.types["Parent"] = Schema("Parent", "Parent", Properties([]), 0)
        right.types["Child"] = Schema("Child", None, Properties([]), 3)
        changes = schemas.Comparison(left, right, "Variation")
        self.assertFalse(changes.before.paths("Child"))
        self.assertFalse(changes.after.paths("Child"))
        self.assertEqual(changes.before.lineage("Child")[-1]["stop"], "cycle")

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
            with closing(sqlite3.connect(catalog.location("1", None) / "catalog.sqlite")) as db:
                compare.Catalog(db, "2", catalog.SCHEMA)
