"""Evidence boundaries for AssetNav's reflected types and function declarations."""

from pathlib import Path
import sqlite3
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools.asset_nav import catalog, native, cli as nav, registration
from tools.asset_nav.tests.test_cli import complete
from tools.voyage_tools.reflection import Mappings, Properties, Property, PropertyType, Schema


def mappings():
    root = Schema("Object", None, Properties([]), 0)
    field = Property("Rows", PropertyType("Array", arguments=(PropertyType("Object"),)), 0, 1)
    widget = Schema("Widget", "Object", Properties([field]), 1)
    return Mappings({"Object": root, "Widget": widget}, {})


class RegistrationTests(unittest.TestCase):
    def test_map_value_uses_the_class_constraint_and_not_the_class_object_itself(self):
        ro = bytearray(512)
        struct.pack_into("<3Q", ro, 0, 1064, 1144, 1224)
        ro[400:406] = b"Views\0"
        for i, (tag, offset) in enumerate(((17, 1), (20, 0), (23, 64))):
            struct.pack_into("<Q16xB23xHH4xQQ", ro, 64 + i*80, 1400, tag, 1, offset, 101, 102)
        owners = {100: "UParent", 101: "UClass", 102: "UView"}
        links = {100: [(0, 1, 1000, 3)]}
        props = {"Views": SimpleNamespace(type="Map<Name, Object>")}
        classes = {"Parent": SimpleNamespace(properties=props)}
        def targets():
            section = registration._Section(1000, 1512, bytes(ro))
            return list(registration._object_fields(section, owners, links, classes))
        self.assertEqual(targets(), [("Parent", "Views", "Class", "View")])
        ro[64 + 24] = 18
        self.assertEqual(targets(), [("Parent", "Views", "Object", "Class")])
        ro[144 + 24] = 21
        self.assertEqual(targets(), [])

    def test_exact_owner_and_link_are_required_even_for_identical_names(self):
        # Two classes reference the same name. Only one class links the function.
        ro = bytearray(512)
        rw = bytearray(256)
        struct.pack_into("<QQQ", ro, 0, 1050, 2200, 3050)
        ro[200:216] = "UWidget\0".encode("utf-16le")
        struct.pack_into("<7QI", ro, 64, 1050, 0, 2200, 3080, 2256, 0, 0, 18)
        struct.pack_into("<QQ", ro, 256, 1090, 2300)
        ro[300:308] = b"Changed\0"
        for pos, owner in ((96, 1050), (144, 1070)):
            struct.pack_into("<4QHHIII", rw, pos, owner, 0, 2300, 0, 0, 0, 0x45, 0x40401, 0)
        code = registration._Section(1000, 2000, b"")
        rdata = registration._Section(2000, 2512, bytes(ro))
        data = registration._Section(3000, 3256, bytes(rw))
        owners, types, links = registration._registrations(code, rdata, data, mappings())
        functions, report = registration._functions(code, rdata, data, owners, types, links)
        self.assertEqual(report["linkedNames"], 1)
        fn, = functions
        self.assertEqual((fn["owner"], fn["name"], fn["access"]), ("Widget", "Changed", "private"))
        self.assertEqual((fn["parameters"], fn["returnType"], fn["blueprintCallable"]), ([], "void", False))
        rw[144:192] = rw[96:144]
        with self.assertRaises(registration.UnsupportedRegistration):
            registration._functions(code, rdata, registration._Section(3000, 3256, bytes(rw)), owners, types, links)

    def test_container_elements_are_not_arguments_and_unknown_types_stay_unknown(self):
        ro = bytearray(1024)
        for i, (tag, flags, name) in enumerate(((25, 0, "Value"), (18, 0, "Key"),
                                                 (23, 0x180, "OutMap"), (12, 0x580, "ReturnValue"))):
            struct.pack_into("<Q", ro, i * 8, 1000 + 64 + i * 80)
            pos = 600 + i * 32
            ro[pos:pos+len(name)] = name.encode()
            struct.pack_into("<Q8xQB31xQ", ro, 64 + 80 * i, 1000 + pos, flags, tag, 10 + i)
        section = registration._Section(1000, 2024, bytes(ro))
        sig = registration._signature(section, 1000, 4, {11: "Widget"})
        param, = sig["parameters"]
        self.assertEqual(param["type"], "Map<Object<Widget>, Struct<?>>")
        self.assertTrue(param["out"])
        self.assertEqual((sig["signature"], sig["returnType"]), ("partial", "Bool"))
        with self.assertRaises(registration.UnsupportedRegistration):
            registration._signature(section, 1016, 1, {})


class ReflectionTests(unittest.TestCase):
    def setUp(self):
        root = catalog.REPO / "Tmp/tools/AssetNav"
        root.mkdir(parents=True, exist_ok=True)
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir=root)))
        self.game = SimpleNamespace(root=folder, reflection=mappings())
        self.exe = folder / native.EXECUTABLE
        self.exe.parent.mkdir(parents=True)
        self.exe.write_bytes(b"test")
        self.mapping = folder / "example.usmap"
        self.mapping.write_bytes(b"mapping")
        self.source = dict(schema=catalog.SCHEMA, mapping=str(self.mapping.relative_to(catalog.REPO)))
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.packages = {
            "Parent": complete("Parent", dict(Name="Parent_C", ClassDefaultObject=dict(ObjectPath="/Game/Parent.1"),
                SuperStruct=dict(ObjectPath="/Script/Test", ObjectName="Class'Widget'"))),
            "Child": complete("Child", dict(Name="Child_C", ClassDefaultObject=dict(ObjectPath="/Game/Child.1"),
                SuperStruct=dict(ObjectPath="/Game/Parent.0")))}
        catalog.prepare(self.db, self.source, set(self.packages))
        catalog.scan(self.db, self)

    def inspect(self, path):
        return self.packages[path]

    def query(self, *args):
        return native.query(self.db, nav.arguments(args), self.game, self.source)

    def test_nonserialized_fields_and_overlapping_function_names(self):
        funcs = [dict(owner=n, name="Changed") for n in ("Object", "Widget")]
        with patch.object(native, "registrations", return_value=({"Widget": "UWidget"}, funcs, [], {})):
            native.ensure(self.db, self.game, self.source)
            self.assertFalse(native.ensure(self.db, self.game, self.source)[1])
        info = self.query("fields", "Child", "--name", "rows")
        self.assertEqual([s["name"] for s in info["lineage"]], ["Child_C", "Parent_C", "Widget", "Object"])
        self.assertEqual(info["results"][0]["type"], "Array<Object>")
        self.assertEqual(self.query("fields", "Child", "--local")["total"], 0)
        self.assertEqual(self.query("method", "changed")["total"], 2)
        self.assertEqual(self.query("methods", "UWidget", "--local")["total"], 1)
        self.assertTrue(self.query("methods", "Child_C", "--limit", "1")["truncated"])
        self.exe.write_bytes(b"replaced")
        with self.assertRaisesRegex(ValueError, "inputs changed"):
            self.query("method", "Changed")

    def test_replaced_mapping_cannot_be_mixed_with_previous_exports(self):
        native.ensure(self.db, self.game, self.source)
        self.mapping.write_bytes(b"replacement")
        with self.assertRaisesRegex(ValueError, "--rebuild"):
            catalog.prepare(self.db, self.source, set(self.packages))
        with self.assertRaisesRegex(ValueError, "--rebuild"):
            native.ensure(self.db, self.game, self.source)

    def test_missing_registration_data_never_becomes_a_negative_result(self):
        report, _ = native.ensure(self.db, self.game, self.source)
        self.assertEqual(report["status"], "mapping-only")
        self.assertEqual(self.query("fields", "Widget")["total"], 1)
        with self.assertRaisesRegex(ValueError, "unavailable"):
            self.query("method", "Changed")
        self.db.execute("UPDATE objects SET super_name=NULL WHERE name='Parent_C'")
        self.assertEqual(self.query("lineage", "Child")["stoppedAt"], "unresolved-parent")

    def test_upgrade_only_reloads_packages_whose_native_parent_name_was_lost(self):
        with self.db:
            self.db.execute("ALTER TABLE objects DROP COLUMN super_name")
            native.upgrade(self.db)
        self.assertEqual(self.db.execute("SELECT path FROM packages WHERE indexed=0").fetchall(), [("Parent",)])
        catalog.scan(self.db, self)
        native.ensure(self.db, self.game, self.source)
        self.assertEqual(self.query("lineage", "Child")["stoppedAt"], "root")

    def test_duplicate_leaf_names_do_not_share_generated_declarations(self):
        self.game.reflection.types["Child_C"] = Schema("Child_C", "Parent_C", Properties([]), 0)
        self.game.reflection.types["Parent_C"] = Schema("Parent_C", "Widget", Properties([]), 0)
        native.ensure(self.db, self.game, self.source)
        with self.db:
            src = self.db.execute("INSERT INTO packages(path,name,status,indexed) VALUES "
                                  "('Other','/Plugin/Child','ok',1)").lastrowid
            self.db.execute("INSERT INTO objects(src,ordinal,name,default_path,super_path) VALUES "
                            "(?,0,'Child_C','/Plugin/Child.1','/Game/Parent.0')", (src,))
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            self.query("lineage", "Child")
        line = self.query("lineage", "/Game/Child")["lineage"]
        self.assertFalse(line[0]["mapped"])
        self.assertTrue(line[1]["mapped"])
