"""Focused diagnostics keep package provenance, Kismet indices and native addresses."""

import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from unittest.mock import patch

from .. import asset_query, executable, retoc
from ..inspection import AssetReader, PackageInspection
from ..paths import REPO
from ..reflection import EnumDefinition, Mappings, Properties, Property, PropertyType, Schema


class Files(dict):
    ContainsKey = dict.__contains__

    @property
    def Values(self):
        return self.values()


class QueryTests(unittest.TestCase):
    def setUp(self):
        owner = REPO / "Tmp/VoyageTools"
        owner.mkdir(parents=True, exist_ok=True)
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(dir=owner)))
        self.mod = self.root / "Mod_P.utoc"
        self.path = "Voyage/Content/Test/Example.umap"
        self.files = Files({self.path: SimpleNamespace(Path=self.path, IsUePackage=True)})
        self.reader = AssetReader(SimpleNamespace(steam_build_id="42"), object(),
                                  [SimpleNamespace(Files=self.files)], None, [self.mod], mod_container=self.mod)

    def test_inventory_only_mod_extraction_checks_ownership_before_mounting_dependencies(self):
        output = self.root / "request"
        with self.assertRaisesRegex(ValueError, "exactly one"):
            self.reader.extract("/Game/Test/Stock", output)
        self.assertFalse(output.exists())

        stock = [self.root / "global.utoc", self.root / "pakchunk0-Windows.utoc"]
        def convert(sources, paths):
            self.assertEqual(sources, [stock[0], self.mod, stock[1]])
            self.assertEqual(paths, [self.path])
            return {self.path: b"map", self.path[:-5] + ".uexp": b"exports", "scriptobjects.bin": b"scripts"}

        with (patch("tools.voyage_tools.inspection.stock_containers", return_value=stock),
              patch.object(retoc, "_convert", convert)):
            self.assertEqual(self.reader.find("eXaMpLe"), [self.path])
            header = self.reader.extract("/Game/Test/Example", output)
            self.assertEqual(header.read_bytes(), b"map")
            record = json.loads((output / "extraction-manifest.json").read_text())
            self.assertEqual((record["source"], record["steamBuildId"]), ("Mod", "42"))
            with self.assertRaises(FileExistsError):
                self.reader.extract(self.path, output)

    def test_incomplete_stock_mounts_cannot_silently_drop_optional_bulk(self):
        self.reader.mod_container = None
        self.reader.containers = [self.root / "global.utoc", self.root / "pakchunk0-Windows.utoc"]
        stock = self.reader.containers + [self.root / "pakchunk0optional-Windows.utoc"]
        with (patch("tools.voyage_tools.inspection.stock_containers", return_value=stock),
              self.assertRaisesRegex(ValueError, "Incomplete")):
            self.reader.extract(self.path, self.root / "request")

    def test_ambiguous_mount_and_unexpected_output_are_errors(self):
        asset = self.path.replace(".umap", ".uasset")
        self.files[asset] = SimpleNamespace(Path=asset, IsUePackage=True)
        with self.assertRaisesRegex(ValueError, "exactly one"):
            self.reader.resolve("/Game/Test/Example")
        self.assertEqual(self.reader.resolve(self.path), self.path)
        output = self.root / "candidate"
        files = {p: b"data" for p in (self.path, asset, asset.replace(".uasset", ".uexp"), "scriptobjects.bin")}
        with patch.object(retoc, "_convert", return_value=files), self.assertRaisesRegex(ValueError, "unexpected"):
            retoc.extract_paths([self.mod], {self.path: output})
        self.assertFalse(output.exists())

    def test_logic_and_links_retain_original_indices_and_unavailable_bytecode(self):
        package = PackageInspection("/Game/Owner", 6, {
            2: dict(Type="Function", Name="Unknown"),
            4: dict(Type="Function", Name="Start", ScriptBytecode=[
                dict(Token="EX_VirtualFunction", StatementIndex=13, Function="Launch")]),
            5: dict(Type="Object", Properties=dict(Mesh=dict(AssetPathName="/Game/Remote.Remote"))),
        }, (), 0)
        unknown, call = asset_query.view(package, "logic")
        self.assertEqual(unknown["kind"], "unavailable")
        self.assertEqual((call["ordinal"], call["name"], call["offset"]), (4, "Launch", 13))
        link, = asset_query.view(package, "references")
        self.assertEqual((link["ordinal"], link["target"]), (5, "/Game/Remote"))
        with self.assertRaisesRegex(ValueError, "readable function"):
            list(asset_query.operations(package, "Missing"))

    def test_missing_override_is_distinct_from_zero_and_explicit_null(self):
        package = PackageInspection("/Game/Owner", 3, {
            0: dict(Name="Inherited", Properties={}),
            1: dict(Name="Zero", Properties={"Value": 0}),
            2: dict(Name="Null", Properties={"Value": None}),
        }, (), 0)
        self.assertEqual(list(package.overrides("Value")), [(1, "Zero", 0), (2, "Null", None)])

    def test_declarations_keep_duplicate_owners_and_enum_aliases(self):
        fields = Properties([Property("Value", PropertyType("Float"), 1, 1)])
        mapping = Mappings({}, {}, tuple(Schema("Shared", None, fields, 2, mount)
                                        for mount in ("/Script/A", "/Script/B")),
                           (EnumDefinition("Mode", ((0, "None"), (0, "Default"))),))
        rows = list(asset_query.declarations(mapping, field="Value"))
        self.assertEqual([row["package"] for row in rows], ["/Script/A", "/Script/B"])
        enum, = asset_query.declarations(mapping, "Mode")
        self.assertEqual(len(enum["entries"]), 2)

    def test_names_use_string_start_and_do_not_duplicate_substring_hits(self):
        image = SimpleNamespace(ro=SimpleNamespace(base=100, data=b"OneThing\0\0" + "Thing".encode("utf-16-le")),
                                rw=SimpleNamespace(base=200, data=b""))
        names = list(executable.names(image, ["thing", "One"]))
        self.assertEqual([(n.address, n.text) for n in names], [(100, "OneThing"), (110, "Thing")])
        self.assertEqual(list(executable.names(image, ["Absent"])), [])
