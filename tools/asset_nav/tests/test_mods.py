"""Independent cooked snapshots must not leak IDs, old providers or stale results."""

from contextlib import closing, nullcontext, redirect_stderr
from io import StringIO
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.asset_nav import catalog, cli, editor, execute, projects, schemas
from tools.asset_nav.tests.test_calls import blueprint, direct, virtual
from tools.asset_nav.tests.test_cli import complete
from tools.asset_nav.tests.test_logic import function
from tools.voyage_tools.inspection import ExportIssue, PackageInspection
from tools.voyage_tools.reflection import Mappings, Properties, Schema


def template(name):
    return dict(Template=dict(ObjectName=name, ObjectPath=f"/Game/{name}.0"))


class ModTests(unittest.TestCase):
    def setUp(self):
        root = catalog.REPO / "Tmp/tools/AssetNav"
        root.mkdir(parents=True, exist_ok=True)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir=root)))
        self.mapping = self.folder / "test.usmap"
        self.mapping.touch()
        self.containers = {}
        self.stock = {
            "Base": complete("Base", dict(Properties=dict(Label="original"), AssetPathName="/Game/Old.Old"),
                             function(virtual("OldCall"))),
            "Old": complete("Old", template("Base")),
            "Parent": complete("Parent", blueprint("Parent"), {}, dict(function(virtual("Trace")), Name="Start")),
        }
        game = SimpleNamespace(steam_build_id="42", open_assets=self.open_assets)
        self.enterContext(patch.object(catalog.Game, "open", return_value=game))
        self.enterContext(patch.object(catalog, "stock_source", return_value=self.reader()))
        self.enterContext(patch.object(catalog, "location", return_value=self.folder))
        self.enterContext(patch.object(catalog.native, "index", return_value=({"status": "indexed"}, False)))
        catalog.build_catalog(game, self.folder, None, False, progress=None)
        with closing(sqlite3.connect(self.folder / "catalog.sqlite")) as db:
            db.execute("CREATE TABLE class_types(name TEXT, parent TEXT, cpp TEXT)")

    def reader(self, path=None):
        packages = self.containers[path] if path else self.stock
        return SimpleNamespace(steam_build_id="42", cue_commit="reader", mapping=self.mapping, acl=False,
                               containers=[path] if path else [], inventory=lambda: set(packages), inspect=packages.get)

    def open_assets(self, path=None):
        return nullcontext(self.reader(path))

    def index(self, name, *groups):
        files = []
        for i, group in enumerate(groups):
            path = self.folder / f"{name}-{i}.utoc"
            for part in (path, path.with_suffix(".ucas")):
                if not part.exists():
                    part.touch()
            self.containers[path] = group
            files.append(str(path))
        return catalog.index_mod(cli.arguments(["index-mod", name, *files]))

    def query(self, line):
        return cli.query(cli.arguments(line.split()))

    def test_registry_retains_stock_and_mod_package_providers_even_without_a_local_registry(self):
        self.index("Example", {"Base": complete("Base", {}), "Extra": complete("Extra", {})})
        stock = self.folder / "stock.pak"
        stock.touch()
        asset = dict(PackageName="/Game/Base", ObjectPath="/Game/Base.Base", AssetClass="WidgetBlueprint")
        reader = SimpleNamespace(inventory=lambda: [SimpleNamespace(path="Voyage/AssetRegistry.bin", size=1)],
                                 read_bytes=lambda name: b"x", mount_point="Voyage/")
        with (patch.object(catalog.Game.open.return_value, "open_paks", return_value=nullcontext(reader), create=True),
              patch("tools.asset_nav.paks.stock_chunks", return_value=[stock]),
              patch("tools.asset_nav.paks._reader", return_value="reader"),
              patch("tools.asset_nav.registry._decode", return_value=[asset])):
            page = self.query("registry --package Base --mod Example")
            row, = page["results"]
            self.assertIsNone(row["mod"])
            self.assertEqual([p["mod"] for p in row["packageProviders"]], [None, "Example"])
            unlisted = self.query("registry --package /Game/Extra --mod Example")
            self.assertEqual(unlisted["total"], 0)
            self.assertEqual(unlisted["packageProviders"][0]["mod"], "Example")

    def test_selected_packages_can_displace_earlier_stock_hits_before_limiting(self):
        self.index("Example", {"Z": complete("Z", template("Base"), function(virtual("OldCall")),
                                             dict(AssetPathName="/Game/Base.Base"))})
        for query, key in (("find Game", "name"), ("search Label", "package"),
                           ("callers OldCall", "package"), ("users Old --depth 2", "source")):
            with self.subTest(query=query):
                result = self.query(query + " --mod Example --limit 1")
                self.assertEqual(result["selectedTotal"], 1)
                self.assertTrue(result["truncated"])
                self.assertEqual(result["results"][0][key], "/Game/Z")
                self.assertEqual(result["modPackages"], {"/Game/Z": "Example"})
                stock = self.query(query + " --limit 1")
                self.assertNotIn("selectedTotal", stock)
                self.assertEqual(result["total"], stock["total"] + 1)
        path = self.query("path Z Old --depth 2 --mod Example")
        self.assertEqual([hop["target"] for hop in path["hops"]], ["/Game/Base", "/Game/Old"])

    def test_update_keeps_read_errors_and_overrides_separate_and_skips_stale_snapshots(self):
        failed = PackageInspection("/Game/Base", 1, {}, (ExportIssue(0, "ParserException", "bad slot"),), 0)
        self.index("Example", {"Base": failed, "Extra": complete("Extra")})
        self.index("Other", {"Old": complete("Old")})
        (self.folder / "Other-0.ucas").write_bytes(b"new")
        with patch.object(schemas, "load", side_effect=ValueError("missing mapping")):
            report = self.query("compare 42 42")["compatibility"]
        self.assertEqual(report["schemas"]["state"], "unavailable")
        self.assertEqual(report["indexedMods"], ["Example"])
        self.assertEqual(report["staleMods"][0]["mod"], "Other")
        self.assertEqual(report["directOverrides"]["byStockChange"], {"unchanged": 1})
        cooked, = report["cookedSchemas"]["results"]
        self.assertEqual((cooked["mod"], cooked["coverage"], cooked["readable"], cooked["unreadable"]),
                         ("Example", "unavailable", 1, 1))
        self.assertIsNone(cooked["exports"])
        self.assertIsNone(report["cookedSchemas"]["withMatches"])
        self.assertIsNone(report["cookedSchemas"]["withUnmapped"])
        self.assertEqual(report["cookedSchemas"]["withReadErrors"], 1)
        error, = report["readErrors"]["results"]
        self.assertEqual((error["ordinal"], error["package"]), (0, "/Game/Base"))
        with patch.object(schemas, "load", side_effect=ValueError("missing mapping")):
            current = self.query("compare 42")["compatibility"]
        self.assertEqual(current["indexedMods"], ["Example", "Other"])
        self.assertEqual(current["staleMods"], [])

    def test_refresh_failure_never_overlays_the_old_snapshot(self):
        self.index("Broken", {"A": complete("A")})
        self.index("Fresh", {"Current": complete("Current")})
        (self.folder / "Broken-0.ucas").write_bytes(b"edited")
        with patch.object(catalog, "publish_mod", side_effect=ValueError("failed validation")) as publish:
            self.assertEqual(self.query("find Current --mod Fresh")["total"], 1)
            publish.assert_not_called()
            with self.assertRaisesRegex(ValueError, "Cannot refresh Broken: failed validation"):
                self.query("find Game/A --mod Broken")
            result = self.query("find Game/A --all-mods")
            self.assertEqual(result["total"], 0)
            self.assertEqual(result["excludedStale"], {"Broken": "failed validation"})
        self.assertEqual(self.query("find Game/A --mod Broken")["total"], 1)

    def test_cooked_coverage_includes_zero_matches_and_counts_unreadable_slots_before_limiting(self):
        def mapping(slots):
            return Mappings({name: Schema(name, None, Properties([]), size)
                             for name, size in (("Known", 1), ("Changed", slots))}, {})

        layout = schemas.Comparison(mapping(1), mapping(2))
        self.enterContext(patch.object(schemas, "load", return_value=layout))
        issue = ExportIssue(None, "ParserException", "package read failed")
        self.index("Limited", {"Base": PackageInspection("/Game/Base", 3, {0: dict(Type="Known")}, (issue,), 1)})
        self.index("Clean", {"Other": complete("Other", dict(Type="Known"))})
        self.index("Mixed", {"Old": complete("Old", dict(Type="Changed"), dict(Type="Unknown")),
                             "Base": PackageInspection("/Game/Base", None, {}, (issue,), 0)})

        def cooked(options=""):
            return self.query("compare 42 42 " + options)["compatibility"]["cookedSchemas"]

        full = cooked()
        rows = {r["mod"]: r for r in full["results"]}
        self.assertEqual(full["byCoverage"], {"partial": 2, "complete": 1})
        self.assertEqual((rows["Clean"]["coverage"], rows["Clean"]["exports"]), ("complete", 0))
        limited = rows["Limited"]
        self.assertEqual((limited["coverage"], limited["declared"], limited["readable"],
                          limited["unreadable"], limited["exports"], limited["unmapped"]),
                         ("partial", 3, 1, 2, 0, 0))
        self.assertEqual(rows["Mixed"]["unmappedTypes"], {"Unknown": 1})
        self.assertIsNone(rows["Mixed"]["unreadable"])
        short = cooked("--limit 1")
        self.assertEqual((short["total"], short["withMatches"], short["truncated"]), (3, 1, True))
        self.assertEqual((short["withReadErrors"], short["withUnmapped"]), (2, 1))
        self.assertEqual(short["byCoverage"], full["byCoverage"])
        focus = cooked("--package Base")
        self.assertEqual(focus["total"], 2)
        self.assertEqual(focus["byCoverage"], {"partial": 1, "unavailable": 1})
        self.assertEqual(focus["withMatches"], 0)
        self.assertEqual(focus["withUnmapped"], 0)

    def test_parent_snapshot_tracks_recipe_payload_and_original_mapping(self):
        self.enterContext(patch.object(projects, "REPO", self.folder))
        root = self.folder / "mods/Local/Project"
        (root / "Content").mkdir(parents=True)
        (root / "Content/Parent.uasset").touch()
        payload = root / "Content/Parent.uexp"
        payload.touch()
        marker = root / "StockAssets.json"
        marker.write_text(json.dumps(dict(schema=1, steamBuildId="41",
                                          assets=[dict(package="/Game/Base", cookedParent="/Game/Parent")])))
        mapping = self.folder / "old.usmap"
        mapping.touch()

        def read(project, assets, commit, *, game, parents):
            parent, = parents
            self.assertEqual((parent["sourceBuild"], parent["dependencyBuild"]), ("41", "42"))
            self.assertTrue(parent["versionMismatch"])
            reader = editor.EditorReader(None, None, assets)
            reader.inspect = lambda path: complete("Parent")
            return nullcontext(reader)

        self.enterContext(patch.object(editor, "open_project", read))
        self.enterContext(patch.object(projects, "mappings", side_effect={"41": mapping}.__getitem__))
        for path in (payload, marker, mapping):
            catalog.index_project(cli.arguments(["index-project", "Local"]))
            self.assertIsNone(self.query("projects")["projects"][0]["stale"])
            path.write_bytes(path.read_bytes() + b" ")
            with patch.object(catalog, "publish_project", wraps=catalog.publish_project) as publish:
                self.assertIsNone(self.query("projects")["projects"][0]["stale"])
                self.query("projects")
                publish.assert_called_once()
        payload.unlink()
        row, = projects._parents(root, projects.files(root), "42")
        self.assertIn("Missing cooked parent payload", row["error"])
        payload.touch()
        marker.unlink()
        row, = projects._parents(root, projects.files(root), "42")
        self.assertIn("No cookedParent recipe", row["error"])

    def test_overrides_replace_entire_packages_and_rebind_stock_and_mod_children(self):
        self.index("Patch", {"Base": complete("Base", dict(Properties=dict(Label="patch")),
                                               function(virtual("NewCall")))})
        self.index("Other", {"Other": complete("Other", template("Base"))})
        self.assertEqual(self.query("refs Base --all-mods")["total"], 0)
        self.assertEqual(self.query("callers OldCall --all-mods")["total"], 0)
        self.assertEqual(self.query("callers newcall --all-mods")["total"], 1)
        for owner in ("Old", "Other"):
            r = self.query(f"get {owner} Label --all-mods")
            self.assertEqual(r["declarations"], [dict(depth=1, value="patch")])
            self.assertEqual(r["modPackages"]["/Game/Base"], "Patch")
        self.assertEqual(self.query("get Old Label")["declarations"][0]["value"], "original")
        self.assertEqual(self.query("refs Base")["total"], 1)
        self.assertEqual(self.query("find Other")["total"], 0)

    def test_cross_mod_witnesses_and_possible_consumers_survive_conflicts(self):
        self.index("A", {"A": complete("A", template("Base"))})
        self.index("B", {"B": complete("B", template("A"))})
        self.index("C", {"C": complete("a", template("Base"))})
        report = self.query("mods")
        self.assertEqual(report["conflicts"], [dict(package="/Game/A", mods=["A", "C"])])
        self.assertEqual(report["crossModReferences"][0]["providers"], ["A", "C"])
        with self.assertRaisesRegex(ValueError, "Conflicting providers"):
            self.query("find Base --all-mods")
        r = self.query("mod-users Base --depth 2")
        self.assertEqual({m["mod"]: len(m["hops"]) for m in r["possibleConsumers"]}, {"A": 1, "C": 1, "B": 2})
        r = self.query("path B Base --mod A --mod B")
        self.assertEqual([h["example"]["reference"] for h in r["hops"]], ["/Game/A.0", "/Game/Base.0"])
        self.assertEqual(self.query("users Base --mod A")["total"], 2)

    def test_mod_calls_through_another_container_into_stock_blueprint(self):
        self.index("New", {"Entry": complete("Entry", blueprint("Entry"), {},
                                             function(direct("Bridge", "Go", 2)))},
                   {"Bridge": complete("Bridge", blueprint("Bridge", "Parent"), {},
                                       dict(function(virtual("Start")), Name="Go"))})
        r = self.query("callpath Entry Update Start --target-package Parent --mod new")
        self.assertTrue(r["found"])
        self.assertEqual([e["target"]["package"] for e in r["results"]], ["/Game/Bridge", "/Game/Parent"])
        self.assertEqual(self.query("calls Parent Start --mod New")["results"][0]["target"], "Trace")

    def test_failed_reindex_preserves_snapshot_and_changed_input_is_reported(self):
        self.index("Single", {"A": complete("A")})
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            self.index("Single", {"B": complete("B")}, {"B": complete("B")})
        self.assertEqual(self.query("find Game/A --mod Single")["total"], 1)
        (self.folder / "Single-0.ucas").unlink()
        self.assertTrue(self.query("mods")["mods"][0]["stale"])
        self.index("Fresh", {"Other": complete("Other", template("Base"))})
        review = self.query("mod-users Base")
        self.assertIn("Single", review["excludedStale"])
        self.assertEqual(review["possibleConsumers"][0]["mod"], "Fresh")
        with redirect_stderr(StringIO()) as messages:
            result = execute(dict(op="find", fragment="Game/A", all_mods=True))
        self.assertEqual(messages.getvalue(), "")
        self.assertEqual(result, self.query("find Game/A --all-mods"))
        self.assertIn("Single", result["excludedStale"])
        self.assertEqual(result["mods"], ["Fresh"])
        with self.assertRaisesRegex(ValueError, "Stale mod Single"):
            self.query("find Game/A --mod Single")
        (self.folder / "Single-0.ucas").write_bytes(b"new")
        self.assertEqual(self.query("find Game/A --mod Single")["total"], 0)
        self.assertEqual(self.query("find Game/B --mod Single")["total"], 2)

    def test_saved_project_has_its_own_identity_stubs_and_change_detection(self):
        self.enterContext(patch.object(projects, "REPO", self.folder))
        root = self.folder / "mods/Local/Project"
        for file in ("Content/Entry.uasset", "Plugins/Extras/Content/Entry.umap", "Content/Base.uasset"):
            path = root / file
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
        self.index("Local", {"Other": complete("Other")})

        def read(project, assets, commit, *, game, parents):
            reader = editor.EditorReader(None, None, assets)
            reader.stubs = ["/Game/Base"]
            reader.headers = {"/Extras/Entry": [("/ImportMap/3/ObjectName", "import", "/Game/Entry")]}
            reader.inspect = lambda path: inspected(assets[path][1])
            return nullcontext(reader)

        def inspected(name):
            exports = {0: template("Base")} if name == "/Game/Entry" else {0: {}}
            return PackageInspection(name, 1, {} if name == "/Game/Base" else exports, (), 0)

        self.enterContext(patch.object(editor, "open_project", read))
        self.assertEqual(self.query("find Entry --project Local")["total"], 2)
        self.assertEqual(self.query("projects")["projects"][0]["stubs"], ["/Game/Base"])
        self.assertEqual(self.query("find Entry --mod Local")["total"], 0)
        r = self.query("path /Extras/Entry Base --project Local")
        self.assertEqual(r["hops"][0]["example"]["kind"], "import")
        self.assertEqual(r["distance"], 2)
        self.assertNotIn("/Game/Base", r["projectPackages"])
        self.assertEqual(self.query("project-diff Local")["cookedOnly"], ["/Game/Other"])
        self.assertEqual(execute(dict(op="project-diff", project="Local")), self.query("project-diff Local"))
        (root / "Content/UnsavedToGit.uasset").touch()
        self.assertEqual(self.query("projects")["projects"][0]["saved"], 4)
        self.assertEqual(self.query("find UnsavedToGit --project Local")["total"], 1)

    def test_imported_parent_preserves_named_class_and_skips_native_and_local_indices(self):
        parents = [dict(ObjectName="BlueprintGeneratedClass'Parent_C'", ObjectPath=path)
                   for path in ("/Game/Parent", "/Script/Engine", "/Game/Parent.1")]
        editor._class_links({i: dict(SuperStruct=p) for i, p in enumerate(parents)})
        self.assertEqual([p["ObjectPath"] for p in parents],
                         ["/Game/Parent.Parent_C", "/Script/Engine", "/Game/Parent.1"])
