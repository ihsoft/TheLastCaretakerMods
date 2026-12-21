"""Regression cases for the offline UE5.8 producer, independent of a game installation."""

from contextlib import nullcontext
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.register_voyage_mappings import MANIFEST, _replace_entry
from .. import editor_reflection, mapping_capture, mapping_defaults, native_defaults
from ..mapping_attributes import Attributes, Capabilities, HASH, NO_DTOR, POD, ZERO
from ..mapping_cooked import _schema
from ..mapping_coverage import HeaderCoverage
from ..mapping_defaults import _constant
from ..mapping_engine import COMPARISON, comparison_method, supplement
from ..mapping_exe import enum_entries
from ..mapping_settings import parse_settings, read_settings
from ..native import write
from ..paths import REPO
from ..reflection import EnumDefinition, Mappings, Properties, Property, PropertyType, Schema, _Reader
from ..usmap_writer import mapping, serialize


def _game_with_ini(files):
    def read_text(path):
        if path not in files:
            raise FileNotFoundError(path)
        if isinstance(files[path], Exception):
            raise files[path]
        return files[path]

    return SimpleNamespace(open_paks=Mock(return_value=nullcontext(SimpleNamespace(read_text=read_text))))


class OfflineMappingTests(TestCase):
    def test_default_requires_the_same_object_at_the_field_store(self):
        for reg, alias in (("rbx", "bl"), ("rdi", "edi"), ("r12", "r12w")):
            start = [(0, 3, "mov", f"{reg}, rcx"), (3, 3, "mov", f"qword ptr [{reg}], rax")]
            store = (9, 4, "mov", f"byte ptr [{reg} + 0x40], 1")
            self.assertEqual(_constant(start + [store], reg, 64, 1, "Mode"), b"\1")
            for op, args in (("mov", f"{reg}, rdx"), ("xor", f"{alias}, {alias}"),
                             ("lea", f"{reg}, [{reg} + 8]"), ("xchg", f"rax, {reg}")):
                with self.subTest(args=args), self.assertRaisesRegex(ValueError, "Mode"):
                    _constant(start + [(6, 3, op, args), store], reg, 64, 1, "Mode", inherited=True)

    def test_null_object_exit_and_constant_from_cleared_register(self):
        rows = [(0, 3, "mov", "rbx, qword ptr [rcx]"), (3, 3, "test", "rbx, rbx"),
                (6, 2, "je", "0x18"), (8, 2, "xor", "edi, edi"),
                (10, 5, "lea", "rcx, [rbx + 0x108]"), (15, 2, "xor", "edx, edx"),
                (17, 3, "mov", "qword ptr [rcx], rdi"), (20, 4, "mov", "word ptr [rbx + 0x30], di"),
                (24, 1, "pop", "rbx"), (25, 1, "ret", "")]
        self.assertEqual(_constant(rows, "rbx", 48, 1, "Aim"), bytes(1))
        for index, op, args in ((1, "test", "rax, rax"), (2, "je", "0x14"),
                                (5, "mov", "dil, 1"), (5, "lea", "rdi, [rbx]"),
                                (5, "call", "0x400"), (8, "mov", "eax, 1")):
            changed = rows.copy()
            changed[index] = (*rows[index][:2], op, args)
            with self.subTest(args=args), self.assertRaisesRegex(ValueError, "Aim"):
                _constant(changed, "rbx", 48, 1, "Aim")

    def test_null_guard_tail_jump_requires_the_matching_return(self):
        entry = [(0, 3, "mov", "rax, qword ptr [rcx]"), (3, 3, "test", "rax, rax"),
                 (6, 2, "je", "0x13"), (8, 3, "mov", "rdx, rcx"), (11, 3, "mov", "rcx, rax"),
                 (14, 5, "jmp", "0x900"), (19, 1, "ret", "")]
        self.assertEqual(mapping_defaults._initializer(0, entry), 0x900)
        entry[2] = (6, 2, "je", "0xe")
        self.assertEqual(mapping_defaults._initializer(0, entry), 0)

    def test_optional_call_must_rejoin_before_the_store(self):
        call = (2, 5, "call", "0x200")
        store = (7, 4, "mov", "word ptr [rdi + 0x40], 1")
        self.assertEqual(_constant([(0, 2, "je", "0x7"), call, store], "rdi", 64, 1, "Enabled"), b"\1")
        with self.assertRaisesRegex(ValueError, "Enabled"):
            _constant([(0, 2, "je", "0xb"), call, store], "rdi", 64, 1, "Enabled")

    def test_vector_store_requires_an_intact_read_only_constant(self):
        source = (0x20, 8, "movups", "xmm2, xmmword ptr [rip + 0x18]")
        target = (0x30, 8, "movups", "xmmword ptr [rbx + 0x50], xmm2")
        image = Mock()
        raw = struct.pack("<4f", 1.0, 0.5, 0.25, 0.0)
        image.ro.read.return_value = (raw,)
        middle = (0x28, 8, "mov", "dword ptr [rbx + 0x60], 1")
        rows = [source, middle, target]
        self.assertEqual(_constant(rows, "rbx", 80, 16, "Color", image=image), raw)
        image.ro.read.assert_called_once_with("16s", 0x40)
        for op, args in (("call", "0x200"), ("xorps", "xmm2, xmm2"), ("movaps", "xmm2, xmm1")):
            with self.subTest(op=op), self.assertRaisesRegex(ValueError, "Color"):
                _constant([source, (0x28, 8, op, args), target], "rbx", 80, 16, "Color", image=image)
        image.ro.contains.return_value = False
        with self.assertRaisesRegex(ValueError, "Color"):
            _constant(rows, "rbx", 80, 16, "Color", image=image)

    def test_native_store_may_span_two_fields_but_cannot_be_partial_or_ambiguous(self):
        store = (0, 2, "mov", "word ptr [rbx + 0x40], 0x1234")
        other = (0, 2, "mov", "byte ptr [rdi + 0x40], 0")
        self.assertEqual(_constant([other, store], "rbx", 64, 1, "Mode"), b"\x34")
        self.assertEqual(_constant([store], "rbx", 65, 1, "Kind"), b"\x12")
        self.assertIsNone(_constant([other], "rbx", 64, 1, "Mode", inherited=True))
        for rows, size in (([other], 1), ([store], 4), ([store, store], 1),
                           ([(0, 2, "jne", "0x80"), store], 1),
                           ([(0, 2, "mov", "byte ptr [rbx + 64], al")], 1)):
            with self.subTest(rows=rows, size=size), self.assertRaisesRegex(ValueError, "Mode"):
                _constant(rows, "rbx", 64, size, "Mode")

    def test_native_defaults_follow_registered_layout_and_detect_child_override(self):
        mode = PropertyType("Enum", "EMode", (PropertyType("Byte"),))
        settings = [Property("Mode", mode, 0, 1), Property("Enabled", PropertyType("Bool"), 1, 1)]
        data = Property("Settings", PropertyType("Struct", "Settings"), 0, 1)
        types = [Schema("Object", None, Properties([]), 0),
                 Schema("Settings", None, Properties(settings), 2),
                 Schema("Device", "Object", Properties([data]), 1),
                 Schema("Panel", "Device", Properties([]), 0)]
        schema = Mappings({s.name: s for s in types}, {"EMode": {7: "Fast"}})
        init = (0, 1, "mov", "qword ptr [rsi], rax")
        panel = [init]
        classes = {"Device": ([init, (1, 1, "mov", "word ptr [rsi + 0x24], 7")], None), "Panel": (panel, None)}
        fields = {"Device": ("Settings.Mode", "Settings.Enabled")}
        layouts = {"Settings": (8, 4, {"Mode": 4, "Enabled": 5})}
        with (patch.object(native_defaults, "FIELDS", fields),
              patch.object(mapping_defaults, "_constructor", side_effect=lambda image, rows: rows),
              patch.object(mapping_defaults, "_offsets_for", return_value={"Settings": 32}),
              patch.object(editor_reflection, "value_layouts", return_value=layouts)):
            values = mapping_defaults.read_native_defaults(None, schema, classes)
            self.assertEqual(values, {"Device": {"Settings.Mode": "Fast", "Settings.Enabled": False}})
            panel.append((1, 1, "mov", "byte ptr [rsi + 0x25], 1"))
            with self.assertRaisesRegex(ValueError, "Panel overrides"):
                mapping_defaults.read_native_defaults(None, schema, classes)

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
        game = _game_with_ini({
            "Engine/Config/BaseGame.ini": section + "+" + rule,
            "Voyage/Config/DefaultGame.ini": section + "-" + rule,
            "Voyage/Config/Windows/Custom/Steam/WindowsGame.ini":
                section + "+" + rule.replace('"Item"', '"New"'),
        })
        settings = read_settings(game, key_folder="Beta")
        game.open_paks.assert_called_once_with(key_folder="Beta")
        scan, = settings["PrimaryAssetTypesToScan"]
        self.assertEqual(scan["PrimaryAssetType"], "New")
        self.assertEqual(scan["SpecificAssets"][0]["AssetPath"]["PackageName"], "/Game/C")
        self.assertEqual(len(scan["Directories"]), 2)
        with self.assertRaisesRegex(ValueError, "Review"):
            parse_settings([section + "+PrimaryAssetTypeRedirects=unknown"])

    def test_game_ini_requires_both_defaults_and_rejects_ambiguous_overrides(self):
        defaults = {"Engine/Config/BaseGame.ini": "", "Voyage/Config/DefaultGame.ini": ""}
        for missing in defaults:
            game = _game_with_ini({k: v for k, v in defaults.items() if k != missing})
            with self.subTest(missing=missing), self.assertRaisesRegex(ValueError, missing):
                read_settings(game)
        game = _game_with_ini({**defaults, "Voyage/Config/Windows/WindowsGame.ini":
                               ValueError("Ambiguous PAK entry")})
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            read_settings(game)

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
