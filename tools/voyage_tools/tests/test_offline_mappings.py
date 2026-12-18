"""Regression cases for the offline UE5.8 producer, independent of a game installation."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.register_voyage_mappings import MANIFEST, _replace_entry
from .. import mapping_capture
from ..mapping_attributes import Attributes, Capabilities, HASH, NO_DTOR, POD, ZERO
from ..mapping_cooked import _schema
from ..mapping_coverage import HeaderCoverage
from ..mapping_engine import COMPARISON, comparison_method, supplement
from ..mapping_exe import enum_entries
from ..mapping_settings import parse_settings
from ..native import write
from ..paths import REPO
from ..reflection import EnumDefinition, Properties, Property, PropertyType, Schema, _Reader
from ..usmap_writer import mapping, serialize


class OfflineMappingTests(TestCase):
    def test_registry_correction_checks_identity_and_rolls_back_if_manifest_is_locked(self):
        parent = REPO / "Tmp/VoyageTools"
        parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=parent) as temp:
            entry, stage = Path(temp) / "entry", Path(temp) / "stage"
            entry.mkdir()
            stage.mkdir()
            name = "Voyage-1.2.usmap"
            meta = dict(kind="Voyage reflection mappings", steamBuildId="123", engineVersion="5.8",
                        gameVersion="1.2", mappingFile=name)
            write(entry / MANIFEST, meta)
            original = (entry / MANIFEST).read_bytes()
            (entry / name).write_bytes(b"old")
            (stage / name).write_bytes(b"new")
            write(stage / MANIFEST, dict(meta, mappingLength=3))
            with self.assertRaisesRegex(ValueError, "Replacement must match"):
                _replace_entry(entry, stage, dict(meta, steamBuildId="456"))

            replace = Path.replace

            def locked(path, target):
                if target == entry / MANIFEST:
                    raise PermissionError("Locked")
                return replace(path, target)

            with patch.object(Path, "replace", locked), self.assertRaises(PermissionError):
                _replace_entry(entry, stage, meta)
            self.assertEqual((entry / name).read_bytes(), b"old")
            self.assertEqual((entry / MANIFEST).read_bytes(), original)

    def test_packages_aliases_and_nested_slots_survive_serialization(self):
        key = PropertyType("Enum", "Status", (PropertyType("Byte"),))
        array = PropertyType("Array", arguments=(PropertyType("Struct", "Payload"),))
        data = PropertyType("Map", arguments=(key, array))
        fields = Properties([Property("Flags", data, 2, 1, 1 << 63), Property("X", key, 0, 2, 7)])
        packages = ["/Game/One", "/Game/Two"]
        rows = [Schema("Data", None, fields, 3, p, 1, i) for i, p in enumerate(packages)]
        enums = [EnumDefinition("Status", ((-1, "First"), (-1, "Alias")), p, 0) for p in packages]
        raw = serialize(mapping(rows, enums))
        result = _Reader(raw).parse()
        self.assertEqual(result.enum_definitions, tuple(enums))
        self.assertEqual([s.package for s in result.schemas], packages)
        self.assertEqual(tuple(result.schemas[1].properties), tuple(fields))
        self.assertEqual(serialize(result), raw)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            mapping(rows + rows, enums)

    def test_enum_max_respects_namespace_aliases_and_package_collisions(self):
        used = set()
        raw = [(1, "A_One"), (4, "A_Four"), (4, "A_Alias")]
        self.assertEqual(enum_entries("A", raw, 1, "/Script/X", used)[-1], (6, "A_MAX"))
        self.assertEqual(enum_entries("B", raw, 0, "/Script/X", used), tuple(raw))
        self.assertEqual(enum_entries("B", raw, 0, "/Script/Y", used)[-1], (5, "A_MAX"))
        self.assertEqual(enum_entries("E", [(0, "E::Foo"), (1, "E::MAX")], 0,
                                      "/Script/X", used), ((0, "Foo"), (1, "MAX")))

    def test_engine_enum_requires_a_matching_import_and_a_plain_declaration(self):
        header = "UENUM(BlueprintType) enum class EComparisonMethod : uint8 { A, /* note */ B, };"
        enum = comparison_method(header)
        self.assertEqual(enum.entries, ((0, "A"), (1, "B"), (2, "EComparisonMethod_MAX")))
        self.assertEqual(f"{enum.package}.{enum.name}", COMPARISON)
        with self.assertRaisesRegex(ValueError, "Review"):
            comparison_method(header.replace("B,", "B = 7,"))
        with patch("tools.voyage_tools.mapping_engine.ToolPaths.load", side_effect=AssertionError):
            self.assertEqual(supplement(mapping([], []), {"/Script/Other.EComparisonMethod"}, "5.8"),
                             ((), {}))
            self.assertEqual(supplement(mapping([], [enum]), {COMPARISON}, "5.8"), ((), {}))

    def test_header_audit_detects_new_metaclasses_and_checks_package_and_kind(self):
        def schema(name, package, parent=None, kind=2):
            return Schema(name, parent, Properties([]), 0, package, kind, 0)

        native = [schema("Class", "/Script/CoreUObject"),
                  schema("FutureFactory", "/Script/Test", "Class"),
                  schema("DataAsset", "/Script/Engine")]
        headers = HeaderCoverage(mapping(native, []))
        ref = SimpleNamespace(TypeAndId=1, IsScriptImport=True, path="/Script/Test.FutureFactory")
        parent = SimpleNamespace(path="/Script/Engine.DataAsset")
        entry = SimpleNamespace(ClassIndex=ref, ObjectName="Shared", SuperIndex=parent)
        io = SimpleNamespace(ExportMapLength=1, ExportMap=[entry], ImportMap=[ref],
                             CreateFNameFromMappedName=str,
                             ResolveObjectIndex=lambda index: SimpleNamespace(GetPathName=lambda: index.path))
        for package in ("/Game/A", "/Game/B"):
            io.Name = package
            self.assertEqual(headers.scan(io), [(0, "FutureFactory")])
        partial = native + [schema("Shared", "/Game/A")]
        for tail in ([], [schema("Shared", "/Game/B", kind=1)]):
            with self.assertRaisesRegex(ValueError, "/Game/B.Shared"):
                headers.verify(mapping(partial + tail, []))
        report = headers.verify(mapping(partial + [schema("Shared", "/Game/B")], []))
        self.assertEqual(report["blueprintDataAssets"], 2)
        self.assertEqual(report["objectClasses"], 1)
        self.assertEqual(report["missingNativeImports"], [])

    def test_local_class_and_package_import_can_both_have_index_zero(self):
        refs = [SimpleNamespace(TypeAndId=tag << 62, Value=0, IsScriptImport=False, path=name)
                for tag, name in [(2, "/Game/A.A_C"), (0, "/Game/B.B_C")]]
        io = SimpleNamespace(ExportMapLength=2, ImportMap=[],
                             ExportMap=[SimpleNamespace(ClassIndex=ref) for ref in refs],
                             ResolveObjectIndex=lambda ref: SimpleNamespace(GetPathName=lambda: ref.path))
        headers = HeaderCoverage(mapping([], []))
        self.assertEqual(headers.scan(io), [])
        self.assertEqual(headers.classes, {"/Game/A.A_C", "/Game/B.B_C"})

    def test_cooked_bitfield_bool_flags_are_scoped_to_the_declaring_package(self):
        attrs = Attributes({})
        field = SimpleNamespace(GetType=lambda: SimpleNamespace(Name="FBoolProperty"), Name="Initial",
                                ArrayDim=1, PropertyFlags=POD | ZERO | 1, bIsNativeBool=False)
        obj = SimpleNamespace(Name="Literal", ChildProperties=[field], ClassFlags=0, SuperStruct=None)
        packed = _schema(obj, "/Game/A", True, attrs)
        field.bIsNativeBool = True
        plain = _schema(obj, "/Game/B", True, attrs)
        a, b = attrs.link([packed, plain])
        self.assertEqual(a.properties["Initial"].flags, HASH | NO_DTOR | 1)
        self.assertEqual(b.properties["Initial"].flags, HASH | NO_DTOR | POD | ZERO | 1)

    def test_unknown_zero_constructor_does_not_drop_other_flags(self):
        caps = Capabilities(NO_DTOR, 1 << 10)
        attrs = Attributes({"Payload": caps})
        field = Property("Value", PropertyType("Struct", "Payload"), 0, 1, 1 << 63)
        rows = [Schema("Payload", None, Properties([]), 0, "/Script/Test", 1, 1),
                Schema("Child", None, Properties([field]), 1, "/Game/Test", 1, 0)]
        native, cooked = attrs.link(rows, {})
        self.assertFalse(native.flags & 0x8000)
        self.assertFalse(cooked.properties["Value"].flags & ZERO)
        self.assertEqual(cooked.properties["Value"].flags, (1 << 63) | NO_DTOR | 0x40000000)

    def test_cooked_struct_flags_follow_actual_package(self):
        attrs = Attributes({})
        attrs.references["/Game/Widget", "Widget_C", "Value"] = ("/Game/B", "Data")
        first = Schema("Data", None, Properties([]), 0, "/Game/A", 1, 0)
        text = Property("Text", PropertyType("Text"), 0, 1, 0)
        second = Schema("Data", None, Properties([text]), 1, "/Game/B", 1, 0)
        field = Property("Value", PropertyType("Struct", "Data"), 0, 1, 0)
        owner = Schema("Widget_C", None, Properties([field]), 1, "/Game/Widget", 2, 0)
        a, linked, b = attrs.link([first, owner, second], {})
        self.assertNotEqual(a.flags, b.flags)
        self.assertFalse(linked.properties["Value"].flags & NO_DTOR)

    def test_game_ini_layers_remove_old_rule_and_preserve_specific_assets(self):
        section = "[/Script/Engine.AssetManagerSettings]\n"
        rule = ('PrimaryAssetTypesToScan=(PrimaryAssetType="Item",AssetBaseClass="/Script/Voyage.Item",'
                'bHasBlueprintClasses=False,bIsEditorOnly=False,Directories=((Path="/Game/A"),'
                '(Path="/Game/B")),SpecificAssets=("/Game/C.C"),Rules=(Priority=-1))')
        settings = parse_settings([section + "+" + rule, section + "-" + rule + "\n+" +
                                   rule.replace('"Item"', '"New"')])
        scan, = settings["PrimaryAssetTypesToScan"]
        self.assertEqual(scan["PrimaryAssetType"], "New")
        self.assertEqual(scan["SpecificAssets"][0]["AssetPath"]["PackageName"], "/Game/C")
        self.assertEqual(len(scan["Directories"]), 2)
        with self.assertRaisesRegex(ValueError, "Review"):
            parse_settings([section + "+PrimaryAssetTypeRedirects=unknown"])

    def test_full_capture_never_resolves_an_existing_mapping_or_accepts_a_changed_build(self):
        parent = REPO / "Tmp/VoyageTools"
        parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=parent) as temp:
            game = Mock(steam_build_id="123", root=Path(temp))
            game.captured_at_utc.isoformat.return_value = "2026-12-17"
            with (patch.object(mapping_capture, "mappings", side_effect=AssertionError),
                  patch.object(mapping_capture, "_generate", return_value={}),
                  patch.object(mapping_capture.Game, "open", return_value=Mock(steam_build_id="124")),
                  self.assertRaisesRegex(ValueError, "build changed")):
                mapping_capture.capture(game, Path(temp))
            self.assertFalse(list(Path(temp).rglob("mapping-manifest.json")))
