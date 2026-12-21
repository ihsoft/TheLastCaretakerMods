"""Editor mirrors selected by authored graph needs, independent of stock Blueprint imports."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from .. import declaration_pruning, declarations, editor_reflection, native_defaults
from ..graph_declarations import _GraphHeader, render_selection
from ..reflection import EnumDefinition, Mappings, Properties, Property, PropertyType, Schema


class DeclarationTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.root = Path(tmp)
        self.project = self.root / "mods/GPS/Project/Voyage.uproject"
        self.header = self.project.parent / declarations.HEADER
        self.profile = self.project.parent / declarations.PROFILE
        self.header.parent.mkdir(parents=True)
        self.project.touch()
        (self.header.parent / "Voyage.Build.cs").touch()
        self.enterContext(patch.object(declarations, "REPO", self.root))
        self.game = SimpleNamespace(steam_build_id="100", root=self.root)
        self.enterContext(patch.object(declarations.Game, "open", return_value=self.game))

    def test_recovered_struct_only_completes_an_otherwise_known_signature(self):
        tag = editor_reflection.registration._KINDS.index("Struct")
        image = SimpleNamespace(rw=SimpleNamespace(base=0, read=lambda *args: (12, 1)),
                                ro=SimpleNamespace(read=lambda fmt, ptr: {
                                    "1Q": (24,), "Q8xQB": (0, 0x480, tag), "56xQ": (90,)}[fmt]))
        with patch.object(editor_reflection.mapping_exe, "_descriptors", return_value=({}, {101: "Vector"}, {})), \
                patch.object(editor_reflection.mapping_exe, "references", return_value=[101]):
            for arg, expected in (("Str", "decoded"), ("Object<?>", "partial"), ("Delegate", "partial")):
                fn = dict(name="Location", dataSectionOffset="0", signature="partial",
                          returnType="Struct<?>", parameters=[dict(name="Source", type=arg)])
                editor_reflection._complete_signatures(image, [fn])
                self.assertEqual(fn["returnType"], "Struct<Vector>")
                self.assertEqual(fn["signature"], expected)

    def test_add_preview_repeat_and_build_change(self):
        with patch.object(declarations, "generate_header", return_value="#pragma once\n") as render:
            preview = declarations.declare(self.project, "HUD.Top", preview=True)
            self.assertTrue(Path(preview["preview"]).is_file())
            self.assertFalse(self.profile.exists())
            declarations.declare(self.project, "HUD.Top")
            declarations.declare(self.project, "HUD.Top", "Panel.Battery")
            self.assertEqual(json.loads(self.profile.read_bytes())["members"], ["HUD.Top", "Panel.Battery"])
            before = self.header.stat().st_mtime_ns
            render.reset_mock()
            self.assertEqual(declarations.declare(self.project, "HUD.Top")["status"], "current")
            self.assertIsNone(declarations.pending(self.project, self.game))
            self.assertEqual(before, self.header.stat().st_mtime_ns)
            render.assert_not_called()
            self.game.steam_build_id = "101"
            plan = declarations.pending(self.project, self.game)
            self.assertIn(b"Steam build 101", plan.updates[declarations.HEADER])
            self.assertIn(b"Steam build 100", self.header.read_bytes())
            self.profile.write_text("{}")
            with self.assertRaisesRegex(RuntimeError, "Concurrent"):
                plan.accept(self.game, self.root / "recovery")
            self.assertIn(b"Steam build 100", self.header.read_bytes())

    def test_graph_access_follows_native_flags_and_only_exceptions_persist(self):
        def mappings(flags):
            fields = [Property(name, PropertyType("Int"), i, 1, value)
                      for i, (name, value) in enumerate([
                          ("Power", flags), ("Locked", 0x14), ("Hidden", 1),
                          ("Override", 0x14), ("Saved", 4)])]
            types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                     Schema("Socket", "Object", Properties(fields), len(fields), "/Script/Voyage")]
            return Mappings({s.name: s for s in types}, {})

        self.game.reflection = mappings(4)
        with patch.object(editor_reflection, "declarations", return_value=([], [], {})):
            declarations.declare(self.project, "Socket.Locked", "Socket.Hidden",
                                 writes=["Socket.Power", "Socket.Override"], stored=["Socket.Saved"])
            profile = json.loads(self.profile.read_bytes())
            self.assertEqual(profile["writes"], ["Socket.Override"])
            self.assertIn("Socket.Power", profile["members"])
            header = self.header.read_text()
            for name in ("Power", "Override"):
                self.assertIn(f'BlueprintReadWrite, Category="Voyage") int32 {name}', header)
            for name in ("Locked", "Hidden"):
                self.assertIn(f'BlueprintReadOnly, Category="Voyage") int32 {name}', header)
            self.assertIn('UPROPERTY(EditAnywhere, Category="Voyage") int32 Saved', header)
            self.assertIsNone(declarations.pending(self.project, self.game, regenerate=True))
            self.game.steam_build_id = "101"
            self.game.reflection = mappings(0x14)
            plan = declarations.pending(self.project, self.game)
            self.assertIn(b'BlueprintReadOnly, Category="Voyage") int32 Power', plan.updates[declarations.HEADER])

    def test_serialized_storage_survives_pruning_unused_writes(self):
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Socket", "Object", Properties([Property("Port", PropertyType("Int"), 0, 1)]),
                        1, "/Script/Voyage")]
        self.game.reflection = Mappings({s.name: s for s in types}, {})
        with patch.object(editor_reflection, "declarations", return_value=([], [], {})):
            declarations.declare(self.project, writes=["Socket.Port"], serialized=["Socket"])
            self.assertIsNone(declarations.pending(self.project, self.game))
            updates, removed = declaration_pruning._reduce(
                self.game, json.loads(self.profile.read_bytes()), self.header.read_bytes(), set())
            self.assertEqual(removed, ["Socket.Port"])
            self.assertEqual(json.loads(updates[declarations.PROFILE]),
                             dict(schema=1, members=["Socket"], serialized=["Socket"]))
            self.assertIn(b"UPROPERTY() int32 Port", updates[declarations.HEADER])

    def test_only_graph_reads_expose_weak_arrays_after_class_linking(self):
        array = PropertyType("Array", arguments=(PropertyType("WeakObject"),))
        fields = [Property(name, array, i, 1) for i, name in enumerate(("Nearby", "Selected", "Saved"))]
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Actor", "Object", Properties([]), 0, "/Script/Engine"),
                 Schema("Tracker", "Object", Properties(fields), 3, "/Script/Voyage")]
        mappings = Mappings({s.name: s for s in types}, {})
        targets = [("Tracker", p.name, "WeakObject", "Actor") for p in fields]
        profile = dict(schema=1, members=["Tracker." + p.name for p in fields], stored=["Tracker.Saved"])
        text, _ = render_selection(mappings, profile, ([], targets))
        self.assertIn("UPROPERTY() TArray<TWeakObjectPtr<AActor>> Nearby;", text)
        self.assertEqual(text.count("virtual void PostCDOContruct()"), 1)
        self.assertEqual(text.count("CPF_BlueprintVisible | CPF_BlueprintReadOnly"), 2)
        self.assertIn("GET_MEMBER_NAME_CHECKED(UTracker, Selected)", text)
        self.assertNotIn("GET_MEMBER_NAME_CHECKED(UTracker, Saved)", text)
        with self.assertRaisesRegex(ValueError, "read-only weak arrays"):
            render_selection(mappings, dict(profile, writes=["Tracker.Nearby"]), ([], targets))
        storage = dict(schema=1, members=["Tracker.Saved"], stored=["Tracker.Saved"])
        text, _ = render_selection(mappings, storage, ([], targets))
        self.assertNotIn("PostCDOContruct", text)

    def test_default_components_use_registered_types_and_survive_pruning(self):
        fields = [Property(name, PropertyType("Object"), i, 1, 0x80000)
                  for i, name in enumerate(("Pump", "Filter", "Other"))]
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Actor", "Object", Properties([]), 0, "/Script/Engine"),
                 Schema("ActorComponent", "Object", Properties([]), 0, "/Script/Engine"),
                 Schema("Device", "Actor", Properties(fields), 3, "/Script/Voyage"),
                 Schema("Motor", "ActorComponent", Properties([]), 0, "/Script/Voyage")]
        self.game.reflection = Mappings({s.name: s for s in types}, {})
        targets = [("Device", field.name, "Object", "Motor") for field in fields]
        with patch.object(editor_reflection, "declarations", return_value=([], targets)):
            declarations.declare(self.project, "Device.Other", subobjects=["Device.Filter", "Device.Pump"])
            body = self.header.read_text()
            self.assertEqual(body.count("inline ADevice::ADevice()"), 1)
            self.assertEqual(body.count("CreateDefaultSubobject"), 2)
            self.assertLess(body.index('Pump = CreateDefaultSubobject<UMotor>(TEXT("Pump"))'),
                            body.index('Filter = CreateDefaultSubobject<UMotor>(TEXT("Filter"))'))
            self.assertIsNone(declarations.pending(self.project, self.game))
            updates, removed = declaration_pruning._reduce(
                self.game, json.loads(self.profile.read_bytes()), self.header.read_bytes(), set())
            self.assertEqual(removed, ["Device.Other"])
            self.assertEqual(updates[declarations.HEADER].count(b"CreateDefaultSubobject"), 2)

    def _root_components(self):
        fields = [Property("View", PropertyType("Object"), 0, 1, 0x80000)]
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Actor", "Object", Properties([]), 0, "/Script/Engine"),
                 Schema("ActorComponent", "Object", Properties([]), 0, "/Script/Engine"),
                 Schema("SceneComponent", "ActorComponent", Properties([]), 0, "/Script/Engine"),
                 Schema("Outlet", "Actor", Properties(fields), 1, "/Script/Voyage"),
                 Schema("Station", "Actor", Properties([]), 0, "/Script/Voyage"),
                 Schema("Display", "SceneComponent", Properties([]), 0, "/Script/Voyage"),
                 Schema("Motor", "ActorComponent", Properties([]), 0, "/Script/Voyage")]
        self.game.reflection = Mappings({s.name: s for s in types}, {})
        targets = [("Outlet", "View", "Object", "Display")]
        self.enterContext(patch.object(editor_reflection, "declarations", return_value=([], targets)))

    def test_root_components_keep_instance_names_without_synthetic_properties(self):
        self._root_components()
        roots = ["Outlet.View", "Station.VehicleMesh=Display"]
        declarations.declare(self.project, "Motor", roots=roots)
        self.assertEqual(declarations.declare(self.project, roots=roots)["status"], "current")
        body = self.header.read_text()
        self.assertIn('View = CreateDefaultSubobject<UDisplay>(TEXT("View"));', body)
        self.assertIn('SetRootComponent(View);', body)
        self.assertIn('SetRootComponent(CreateDefaultSubobject<UDisplay>(TEXT("VehicleMesh")));', body)
        self.assertNotIn("TObjectPtr<UDisplay> VehicleMesh", body)
        updates, removed = declaration_pruning._reduce(
            self.game, json.loads(self.profile.read_bytes()), self.header.read_bytes(), set())
        self.assertEqual(removed, ["Motor"])
        self.assertEqual(json.loads(updates[declarations.PROFILE])["members"], ["Display", "Outlet.View", "Station"])
        self.assertEqual(updates[declarations.HEADER].count(b"SetRootComponent("), 2)

    def test_root_rejects_conflicts_and_non_scene_components(self):
        self._root_components()
        for roots, error in [(["Station.Mesh=Motor"], "scene component"),
                             (["Station.Mesh=Display", "Station.Other=Display"], "Multiple root"),
                             (["Outlet.view=Display"], "Duplicate component instance"),
                             (["Station.Mesh=Bad-Type"], r"Invalid C\+\+ identifier")]:
            with self.subTest(roots=roots), self.assertRaisesRegex(ValueError, error):
                declarations.declare(self.project, subobjects=["Outlet.View"], roots=roots)
        self.assertFalse(self.header.exists())

    def test_default_components_require_an_instanced_component_field(self):
        fields = [Property("Sensor", PropertyType("Object"), 0, 1, 0x80000),
                  Property("Reference", PropertyType("Object"), 1, 1)]
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Actor", "Object", Properties([]), 0, "/Script/Engine"),
                 Schema("ActorComponent", "Object", Properties([]), 0, "/Script/Engine"),
                 Schema("Device", "Actor", Properties(fields), 2, "/Script/Voyage")]
        self.game.reflection = Mappings({s.name: s for s in types}, {})
        for field, target, error in [("Reference", "ActorComponent", "instanced object"),
                                     ("Sensor", "Object", "concrete component")]:
            with self.subTest(field=field), patch.object(editor_reflection, "declarations",
                    return_value=([], [("Device", field, "Object", target)])):
                with self.assertRaisesRegex(ValueError, error):
                    declarations.declare(self.project, subobjects=["Device." + field])
                self.assertFalse(self.header.exists())

    def test_value_can_point_back_to_the_class_that_owns_it(self):
        parent = Property("Parent", PropertyType("Object"), 0, 1)
        field = Property("Unlock", PropertyType("Struct", "UnlockData"), 0, 1)
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Skill", "Object", Properties([field]), 1, "/Script/Voyage"),
                 Schema("UnlockData", None, Properties([parent]), 1, "/Script/Voyage")]
        mappings = Mappings({s.name: s for s in types}, {})
        profile = dict(schema=1, members=["Skill.Unlock", "UnlockData.Parent"])
        text, _ = render_selection(mappings, profile, ([], [("UnlockData", "Parent", "Object", "Skill")]))
        self.assertLess(text.index("class USkill;"), text.index("TObjectPtr<USkill> Parent;"))
        self.assertLess(text.index("struct FUnlockData"), text.index("class VOYAGE_API USkill"))

    def test_explicit_refresh_repairs_generated_body_without_rewriting_current_files(self):
        with patch.object(declarations, "generate_header", return_value="#pragma once\n"):
            declarations.declare(self.project, "Panel.Battery")
            expected = self.header.read_bytes()
            self.header.write_bytes(expected.removesuffix(b"#pragma once\n"))
            self.assertIsNone(declarations.pending(self.project, self.game))
            check = declarations.declare(self.project, check=True)
            self.assertEqual(check["status"], "outdated")
            self.assertEqual(check["outdated"], [declarations.HEADER.as_posix()])
            self.assertFalse(check["changed"])
            self.assertNotEqual(self.header.read_bytes(), expected)
            with self.assertRaisesRegex(ValueError, "check alone"):
                declarations.declare(self.project, "HUD.Top", check=True)
            preview = declarations.declare(self.project, preview=True)
            self.assertEqual(Path(preview["preview"]).read_bytes(), expected)
            self.assertNotEqual(self.header.read_bytes(), expected)
            self.assertEqual(declarations.declare(self.project)["changed"], [declarations.HEADER.as_posix()])
            self.assertEqual(declarations.declare(self.project, check=True)["status"], "current")
            self.assertEqual(self.header.read_bytes(), expected)
            self.assertEqual(declarations.declare(self.project)["status"], "current")

    def _prune_project(self):
        props = [Property(n, PropertyType("Int"), i, 1) for i, n in enumerate(["Address", "Unused"])]
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Service", "Object", Properties(props), 2, "/Script/Voyage")]
        self.game.reflection = Mappings({s.name: s for s in types}, {})
        self.enterContext(patch.object(editor_reflection, "declarations", return_value=([], [], {})))
        (self.project.parent / "Content").mkdir()
        declarations.declare(self.project, "Service.Address", "Service.Unused")
        return self.enterContext(patch.object(declaration_pruning, "_scan",
                                             return_value=({"address"}, ["/Game/A"], {"/Game/A"})))

    def test_pruning_is_explicit_compiles_before_acceptance_and_keeps_editor_names(self):
        scan = self._prune_project()
        with patch.object(declaration_pruning, "_compile") as compile_copy:
            self.assertIsNone(declarations.pending(self.project, self.game))
            scan.assert_not_called()
            with self.assertRaisesRegex(ValueError, "separately"):
                declarations.declare(self.project, "Service.More", prune=True)
            preview = declarations.declare(self.project, prune=True, preview=True)
            self.assertEqual(preview["removed"], ["Service.Unused"])
            self.assertIn("Unused", self.header.read_text())
            self.assertNotIn("Unused", Path(preview["preview"]).read_text())
            applied = declarations.declare(self.project, prune=True)
            self.assertEqual(applied["removed"], preview["removed"])
            self.assertEqual(json.loads(self.profile.read_bytes())["members"], ["Service.Address"])
            self.assertEqual(declarations.declare(self.project, prune=True)["status"], "current")
            self.assertEqual(compile_copy.call_count, 2)

    def test_prune_fails_closed_on_missing_evidence_type_loss_and_concurrent_edits(self):
        scan = self._prune_project()
        original = self.profile.read_bytes(), self.header.read_bytes()
        with patch.object(declaration_pruning, "_compile") as compile_copy:
            scan.side_effect = ValueError("Incomplete saved package coverage")
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                declarations.declare(self.project, prune=True)
            scan.side_effect = None
            scan.return_value = {"service"}, ["/Game/A"], {"/Game/A"}
            with self.assertRaisesRegex(ValueError, "referenced types"):
                declarations.declare(self.project, prune=True)
            compile_copy.assert_not_called()
            scan.return_value = {"address"}, ["/Game/A"], {"/Game/A"}
            compile_copy.side_effect = RuntimeError("failed compilation")
            with self.assertRaisesRegex(RuntimeError, "failed compilation"):
                declarations.declare(self.project, prune=True)
            compile_copy.side_effect = lambda *args: (self.project.parent / "Content/New.uasset").touch()
            with self.assertRaisesRegex(RuntimeError, "changed during"):
                declarations.declare(self.project, prune=True)
        self.assertEqual(original, (self.profile.read_bytes(), self.header.read_bytes()))

    def test_preserve_unmanaged_and_concurrently_changed_headers(self):
        self.header.write_text("authored")
        with self.assertRaisesRegex(ValueError, "handwritten"):
            declarations.declare(self.project, "Panel.Battery")
        self.assertFalse(self.profile.exists())
        self.header.unlink()
        with patch.object(declarations, "generate_header", return_value="generated"):
            plan = declarations.pending(self.project, self.game, ["Panel.Battery"])
        self.header.write_text("edited")
        with self.assertRaisesRegex(RuntimeError, "Concurrent"):
            plan.accept(self.game, self.root / "work")
        self.assertEqual(self.header.read_text(), "edited")
        self.assertFalse(self.profile.exists())

    def test_sparse_map_value_is_typed_and_missing_evidence_stops_generation(self):
        def schema(name, base, *props):
            return Schema(name, base, Properties(props), len(props), "/Script/Voyage")

        obj = PropertyType("Object")
        panels = PropertyType("Map", arguments=(PropertyType("Name"), obj))
        types = [schema("Object", None), schema("Actor", "Object"), schema("HUD", "Actor"),
                 schema("UserWidget", "Object"), schema("Widget", "Object"),
                 schema("Panel", "UserWidget", Property("Battery", obj, 0, 1)),
                 schema("VoyageHUD", "HUD", Property("Unused", obj, 0, 1), Property("Top", panels, 1, 1))]
        mappings = Mappings({s.name: s for s in types}, {})
        profile = dict(schema=1, members=["VoyageHUD.Top", "Panel.Battery"])
        targets = [("VoyageHUD", "Top", "Object", "Panel"), ("Panel", "Battery", "Object", "Widget")]
        for missing in (targets[:1], targets[1:], targets + targets[:1]):
            with self.assertRaisesRegex(ValueError, "one native registration"):
                _GraphHeader(mappings, profile, [], missing).render("Example", ["VoyageHUD"])
        text = _GraphHeader(mappings, profile, [], targets).render("Example", ["VoyageHUD"])
        self.assertIn("TMap<FName, TObjectPtr<UPanel>> Top;", text)
        self.assertIn("TObjectPtr<UWidget> Battery;", text)
        self.assertNotIn("Unused", text)
        self.assertEqual(mappings.types["VoyageHUD"].slots, 2)

    def test_mutual_references_keep_selected_targets_and_complete_component_storage(self):
        obj = PropertyType("Object")
        sockets = PropertyType("Set", arguments=(obj,))
        module = [Property("Sockets", sockets, 0, 1)]
        port = [Property("State", PropertyType("Int"), 0, 3),
                Property("Owner", PropertyType("WeakObject"), 3, 1),
                Property("Shared", PropertyType("Bool"), 4, 1)]
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Module", "Object", Properties(module), 1, "/Script/Voyage"),
                 Schema("Port", "Object", Properties(port), 5, "/Script/Voyage")]
        mappings = Mappings({t.name: t for t in types}, {})
        profile = dict(schema=1, members=["Module.Sockets", "Port", "Port.Owner", "Port.Shared"],
                       writes=["Port.Shared"], serialized=["Port"])
        targets = [("Module", "Sockets", "Object", "Port"), ("Port", "Owner", "WeakObject", "Module")]
        declarations.validate_profile(profile)
        text = _GraphHeader(mappings, profile, [], targets).render("Example", ["Module"])
        self.assertLess(text.index("class UModule;"), text.index("class VOYAGE_API UPort"))
        self.assertIn("UPROPERTY() int32 State[3];", text)
        self.assertIn("TWeakObjectPtr<UModule> Owner;", text)
        self.assertIn("TSet<TObjectPtr<UPort>> Sockets;", text)
        self.assertIn('BlueprintReadWrite, Category="Voyage") bool Shared', text)
        with self.assertRaisesRegex(ValueError, "writes"):
            declarations.validate_profile(dict(profile, writes=["Port.Missing"]))

    def test_class_defaults_follow_projected_storage_and_refresh_on_the_same_build(self):
        state = PropertyType("Enum", "EState", (PropertyType("Byte"),))
        enum = EnumDefinition("EState", ((0, "Ready"), (1, "Busy")), "/Script/Voyage")
        values = [Property("Mode", state, 0, 1), Property("Limit", PropertyType("Float"), 1, 1)]
        props = [Property("Data", PropertyType("Struct", "Values"), 0, 1),
                 Property("Active", PropertyType("Bool"), 1, 1)]
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Values", None, Properties(values), 2, "/Script/Voyage"),
                 Schema("Device", "Object", Properties(props), 2, "/Script/Voyage")]
        self.game.reflection = Mappings({s.name: s for s in types}, {"EState": dict(enum.entries)},
                                        enum_definitions=(enum,))
        row = {"Active": True, "Data.Mode": "Busy", "Data.Limit": 1.5}
        manifest = {"steamBuildId": "100", "nativeDefaults": {"Device": row}}
        self.enterContext(patch.object(native_defaults, "FIELDS", {"Device": tuple(row)}))
        self.enterContext(patch.object(native_defaults, "mappings", return_value=self.root / "test.usmap"))
        self.enterContext(patch.object(native_defaults, "read", return_value=manifest))
        self.enterContext(patch.object(editor_reflection, "declarations", return_value=([], [])))
        profile = dict(schema=1, members=["Device.Data", "Values.Mode"])
        self.assertEqual(native_defaults.for_profile(self.game, profile), {})
        profile["stored"] = ["Device.Data"]
        self.profile.write_text(json.dumps(profile))
        plan = declarations.pending(self.project, self.game)
        plan.stage(self.project)
        text = self.header.read_text().split("inline UDevice::UDevice()")
        self.assertIn("EState Mode{};", text[0])
        self.assertIn("Data.Mode = EState::Busy;", text[1])
        self.assertNotIn("Active =", text[1])
        self.assertNotIn("Limit =", text[1])
        self.assertIsNone(declarations.pending(self.project, self.game))
        row["Data.Mode"] = "Ready"
        update = declarations.pending(self.project, self.game)
        self.assertIn(b"Data.Mode = EState::Ready;", update.updates[declarations.HEADER])
        complete = dict(schema=1, members=["Device"], serialized=["Device"])
        body, _ = render_selection(self.game.reflection, complete, ([], []), defaults=manifest["nativeDefaults"])
        self.assertIn("Active = true;", body)
        self.assertIn("Data.Limit = 1.5f;", body)
        for field, invalid in (("Data.Mode", "Unknown"), ("Active", 1), ("Data.Limit", float("nan"))):
            with self.subTest(field=field), patch.dict(row, {field: invalid}), self.assertRaises(ValueError):
                declarations.pending(self.project, self.game)
        del row["Active"]
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            declarations.pending(self.project, self.game)

    def test_linear_color_keeps_channel_order_and_alpha_when_pruning(self):
        props = [Property("Color", PropertyType("Struct", "LinearColor"), 0, 1),
                 Property("Other", PropertyType("Float"), 1, 1)]
        channels = [Property(name, PropertyType("Float"), i, 1) for i, name in enumerate("RGBA")]
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("LinearColor", None, Properties(channels), 4, "/Script/CoreUObject"),
                 Schema("Display", "Object", Properties(props), 2, "/Script/Voyage")]
        self.game.reflection = Mappings({s.name: s for s in types}, {})
        row = {"Color": [1.0, 0.5, 0.25, 0.0]}
        manifest = {"steamBuildId": "100", "nativeDefaults": {"Display": row}}
        with (patch.object(native_defaults, "FIELDS", {"Display": ("Color",)}),
              patch.object(native_defaults, "mappings", return_value=self.root / "test.usmap"),
              patch.object(native_defaults, "read", return_value=manifest),
              patch.object(editor_reflection, "declarations", return_value=([], []))):
            declarations.declare(self.project, "Display.Other", stored=["Display.Color"])
            updates, removed = declaration_pruning._reduce(
                self.game, json.loads(self.profile.read_bytes()), self.header.read_bytes(), set())
            self.assertEqual(removed, ["Display.Other"])
            self.assertIn(b"Color = FLinearColor(1.0f, 0.5f, 0.25f, 0.0f);", updates[declarations.HEADER])
            for value in ([1.0] * 3, [True] * 4, [float("inf")] * 4):
                with self.subTest(value=value), patch.dict(row, Color=value), self.assertRaises(ValueError):
                    declarations.pending(self.project, self.game)

    def test_value_struct_defaults_do_not_depend_on_zero_filled_memory(self):
        props = [Property("Point", PropertyType("Struct", "Vector2D"), 0, 1),
                 Property("State", PropertyType("Enum", "EState", (PropertyType("Byte"),)), 1, 1),
                 Property("Flags", PropertyType("Byte"), 2, 1)]
        values = Schema("Values", None, Properties(props), 3, "/Script/Voyage")
        definition = EnumDefinition("EState", ((0, "Ready"),), "/Script/Voyage")
        obj = Schema("Object", None, Properties([]), 0, "/Script/CoreUObject")
        mappings = Mappings({"Values": values, "Object": obj}, {"EState": dict(definition.entries)},
                            enum_definitions=(definition,))
        profile = dict(schema=1, members=["Values.Flags"])
        text, _ = render_selection(mappings, profile, ([], []))
        self.assertIn("FVector2D Point = FVector2D::ZeroVector;", text)
        self.assertIn("EState State{};", text)
        self.assertIn("uint8 Flags{};", text)

    def test_container_tail_is_storage_only(self):
        field = Property("Names", PropertyType("Set", arguments=(PropertyType("Name"),)), 0, 1)
        schema = Schema("Values", None, Properties([field]), 1, "/Script/Voyage")
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"), schema]
        mappings = Mappings({s.name: s for s in types}, {})
        profile = dict(schema=1, members=["Values"])
        for size in (80, 88):
            writer = _GraphHeader(mappings, profile, [], [], layouts={"Values": (size, 8, {"Names": 0})})
            writer.declare("Values", is_class=False)
            text = writer.render("Example", [])
            self.assertEqual("NativeTail[88 - sizeof(Names)]" in text, size == 88)
            self.assertEqual(text.count("UPROPERTY("), 1)

    def test_primary_asset_uses_supplied_base_and_reflected_class_constraint(self):
        obj = PropertyType("Object")
        enum = PropertyType("Enum", "EGroup", (PropertyType("Byte"),))
        props = [Property("Group", enum, 0, 1, 1), Property("Action", obj, 1, 1, 1)]
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Texture2D", "Object", Properties([]), 0, "/Script/Engine"),
                 Schema("VoyageBaseDataAsset", "Object", Properties([]), 0, "/Script/Voyage"),
                 Schema("Item", "VoyageBaseDataAsset", Properties([Property("Icon", obj, 0, 1, 1)]),
                        1, "/Script/Voyage"),
                 Schema("Entry", "Item", Properties(props), 2, "/Script/Voyage"),
                 Schema("ActionBase", "Object", Properties([]), 0, "/Script/Voyage", flags=1)]
        values = {0: "First", 2: "Inventory", 3: "EGroup_MAX"}
        definition = EnumDefinition("EGroup", tuple(values.items()), "/Script/Voyage")
        mappings = Mappings({s.name: s for s in types}, {"EGroup": values}, enum_definitions=(definition,))
        profile = dict(schema=1, members=["Item.Icon", "Entry.Action", "Entry.Group"])
        targets = [("Item", "Icon", "Object", "Texture2D"), ("Entry", "Action", "Class", "ActionBase")]
        text = _GraphHeader(mappings, profile, [], targets).render("Example", ["Entry"])
        self.assertIn('#include "VoyagePrimaryAsset.h"', text)
        self.assertNotIn("class VOYAGE_API UVoyageBaseDataAsset", text)
        self.assertIn("UItem : public UVoyageBaseDataAsset", text)
        self.assertIn("TObjectPtr<UTexture2D> Icon;", text)
        self.assertIn("UENUM(BlueprintType)\nenum class EGroup : uint8 { First = 0, Inventory = 2 };", text)
        self.assertIn("UCLASS(BlueprintType, Abstract)\nclass VOYAGE_API UActionBase", text)
        self.assertIn('EditAnywhere, meta=(AllowAbstract="true")', text)
        self.assertIn("TSubclassOf<UActionBase> Action;", text)
        writer = _GraphHeader(mappings, profile, [], targets)
        self.assertEqual(writer.function_type("Byte<EGroup>"), "TEnumAsByte<EGroup>")
        self.assertIn("enum EGroup : uint8", writer.blocks["EGroup"])
        with self.assertRaisesRegex(ValueError, "Conflicting enum"):
            writer.render("Example", ["Entry"])
        mappings.enum_definitions = (definition, definition)
        with self.assertRaisesRegex(ValueError, "one native Voyage enum"):
            _GraphHeader(mappings, profile, [], targets).render("Example", ["Entry"])

    def test_only_missing_property_tables_with_matching_constructor_and_owner_are_added(self):
        owners = {1: "UService", 2: "UItem", 3: "UOther"}
        links = {1: [(10, 1, 20, 2)]}
        selected = {"Service", "Item", "Other"}
        row = editor_reflection.mapping_exe.Declaration(0, 0, 30, 4, 0)
        tables = ({**owners, 3: "UDifferent"}, dict.fromkeys(owners, row), {})
        with patch.object(editor_reflection.mapping_exe, "_registrations", return_value=tables):
            result = editor_reflection._property_links(None, owners, links, selected)
        self.assertEqual(result, {1: [(10, 1, 20, 2)], 2: [(0, 0, 30, 4)]})

    def test_only_game_flags_decide_whether_calls_need_execution_pins(self):
        profile = dict(schema=1, members=["Service.Query"])
        for override in ("pure", "callable"):
            with self.assertRaisesRegex(ValueError, "schema 1 and members"):
                declarations.validate_profile(dict(profile, **{override: profile["members"]}))
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Service", "Object", Properties([]), 0, "/Script/Voyage")]
        fn = dict(owner="Service", name="Query", access="public", native=True, blueprintCallable=True,
                  parameters=[], returnType="Bool", static=False)
        for flags, expected in (("0x04020401", "BlueprintCallable, BlueprintPure=false"),
                                ("0x44020401", "BlueprintCallable, BlueprintPure=false"),
                                ("0x14020401", "BlueprintPure")):
            writer = _GraphHeader(Mappings({s.name: s for s in types}, {}), profile, [dict(fn, flags=flags)], [])
            self.assertIn(f"UFUNCTION({expected},", writer.render("Example", ["Service"]))

    def test_locator_calls_and_shared_delegate_use_reflected_types(self):
        events = [Property(name, PropertyType("MulticastDelegate"), i, 1)
                  for i, name in enumerate(("Enter", "Leave"))]
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Service", "Object", Properties(events), 2, "/Script/Voyage")]
        enum = EnumDefinition("EArea", ((0, "None"), (5, "Location")), "/Script/Voyage")
        mappings = Mappings({s.name: s for s in types}, {"EArea": dict(enum.entries)}, enum_definitions=(enum,))
        profile = dict(schema=1, members=["Service.Enter", "Service.Leave", "Service.Find"])
        point = dict(name="Location", type="Struct<Vector>", const=True, out=True, reference=True)
        radius = dict(name="Radius", type="Float", const=False, out=False, reference=False)
        kind = dict(radius, name="Kind", type="Enum<EArea, Byte>")
        fn = dict(owner="Service", name="Find", access="public", native=True, blueprintCallable=True,
                  parameters=[point, radius, kind], returnType="Map<Str, Float>", static=False, flags="0x14020401")
        args = [dict(radius, name="Visitor", type="Object<Object>"), dict(radius, name="Key", type="Str")]
        spec = dict(signature="decoded", returnType="void", parameters=args)
        delegates = {"Service." + p.name: ("Visit", spec) for p in events}

        def render():
            return _GraphHeader(mappings, profile, [fn], [], delegates).render("Example", ["Service"])

        text = render()
        self.assertIn("TMap<FString, float> Find(const FVector& Location, float Radius, EArea Kind)", text)
        self.assertEqual(text.count("DELEGATE_TwoParams(FVisit, UObject*, Visitor, FString, Key)"), 1)
        spec["parameters"] = args + [point]
        self.assertIn("DELEGATE_ThreeParams(FVisit, UObject*, Visitor, FString, Key, const FVector&, Location)", render())
        delegates["Service.Leave"] = ("Visit", dict(spec, parameters=[radius]))
        with self.assertRaisesRegex(ValueError, "Conflicting delegate"):
            render()
        fn["access"] = "private"
        with self.assertRaisesRegex(ValueError, "Unsupported editor function"):
            render()

    def test_blueprint_implementable_event_is_an_override_without_a_native_body(self):
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Panel", "Object", Properties([]), 0, "/Script/Voyage")]
        mappings = Mappings({s.name: s for s in types}, {})
        fn = dict(owner="Panel", name="Changed", access="public", native=False, blueprintCallable=False,
                  parameters=[dict(name="Value", type="Struct<Vector>", const=True, out=True, reference=True)],
                  returnType="void", signature="decoded", static=False, flags="0x8420800")
        profile = dict(schema=1, members=["Panel.Changed"])
        body, _ = render_selection(mappings, profile, ([fn], []))
        self.assertIn('UFUNCTION(BlueprintImplementableEvent, Category="Voyage")', body)
        self.assertIn("void Changed(const FVector& Value);", body)
        self.assertNotIn("BlueprintCallable", body)
        for change in (dict(flags="0x420800"), dict(static=True), dict(access="private")):
            with self.assertRaisesRegex(ValueError, "Unsupported editor event"):
                render_selection(mappings, profile, ([dict(fn, **change)], []))

    def test_tagged_storage_keeps_only_authored_fields_and_owned_objects(self):
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Actor", "Object", Properties([]), 0, "/Script/Engine"),
                 Schema("Placement", "Object", Properties([]), 0, "/Script/Voyage", flags=0x1000),
                 Schema("Item", "Object", Properties([
                     Property("Generator", PropertyType("Object"), 0, 1, 0x80000),
                     Property("Dropped", PropertyType("SoftObject"), 1, 1)]), 2, "/Script/Voyage"),
                 Schema("Recipe", None, Properties([
                     Property("Omitted", PropertyType("Int"), 0, 1),
                     Property("Rate", PropertyType("Float"), 1, 1)]), 2, "/Script/Voyage")]
        self.game.reflection = Mappings({s.name: s for s in types}, {})
        targets = [("Item", "Generator", "Object", "Placement"), ("Item", "Dropped", "SoftClass", "Actor")]
        layouts = {"Recipe": (8, 4, {"Omitted": 0, "Rate": 4})}
        with patch.object(editor_reflection, "declarations", return_value=([], targets, {}, layouts)):
            declarations.declare(self.project, stored=["Item.Generator", "Item.Dropped", "Recipe.Rate"])
            body = self.header.read_text()
            self.assertIn("EditInlineNew", body)
            self.assertIn('Instanced, Category="Voyage") TObjectPtr<UPlacement> Generator;', body)
            self.assertIn("TSoftClassPtr<AActor> Dropped;", body)
            self.assertIn("float Rate", body)
            self.assertNotIn("Omitted", body)
            self.assertNotIn("BlueprintRead", body)
            self.assertIn("Recipe", layouts)
            self.assertEqual(declaration_pruning._reduce(
                self.game, json.loads(self.profile.read_bytes()), self.header.read_bytes(), set()), ({}, []))
            with self.assertRaisesRegex(ValueError, "storage-only"):
                declarations.declare(self.project, writes=["Recipe.Rate"])

    def test_private_callback_requires_explicit_selection_and_stable_signature(self):
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Panel", "Object", Properties([]), 0, "/Script/Voyage")]
        self.game.reflection = Mappings({s.name: s for s in types}, {})
        fn = dict(owner="Panel", name="Changed", access="private", native=True, blueprintCallable=False,
                  parameters=[], returnType="void", signature="decoded", static=False, flags="0x40401")
        with patch.object(editor_reflection, "declarations", return_value=([fn], [], {})):
            with self.assertRaisesRegex(ValueError, "Unsupported editor function"):
                declarations.declare(self.project, "Panel.Changed")
            self.assertFalse(self.profile.exists())
            declarations.declare(self.project, "Panel", expose_callbacks=["Panel.Changed"])
            self.assertIn("void Changed()", self.header.read_text())
            self.assertEqual(declarations.declare(self.project)["status"], "current")
            updates, removed = declaration_pruning._reduce(
                self.game, json.loads(self.profile.read_bytes()), self.header.read_bytes(), {"panel"})
            self.assertEqual(removed, ["Panel.Changed"])
            self.assertNotIn("exposeCallbacks", json.loads(updates[declarations.PROFILE]))
            for change in [dict(parameters=[{}]), dict(static=True), dict(access="public"),
                           dict(returnType="Bool"), dict(flags="0x40441"), dict(blueprintCallable=True)]:
                with self.subTest(change=change), patch.dict(fn, change):
                    with self.assertRaisesRegex(ValueError, "private native callback"):
                        declarations.declare(self.project)

    def test_full_value_preserves_unexposed_fields_and_unregistered_storage(self):
        props = [Property("Target", PropertyType("WeakObject"), 0, 1),
                 Property("Name", PropertyType("Name"), 1, 1, 5),
                 Property("Count", PropertyType("Int"), 2, 1, 0x15)]
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Record", None, Properties(props), 3, "/Script/Voyage")]
        mappings = Mappings({s.name: s for s in types}, {})
        profile = dict(schema=1, members=["Record", "Record.Name", "Record.Count"])
        declarations.validate_profile(profile)
        targets = [("Record", "Target", "WeakObject", "Object")]
        with self.assertRaisesRegex(ValueError, "Missing registered value layout"):
            _GraphHeader(mappings, profile, [], targets)
        layouts = {"Record": (40, 4, {"Target": 0, "Name": 28, "Count": 36})}
        writer = _GraphHeader(mappings, profile, [], targets, layouts=layouts)
        writer.declare("Record", is_class=False)
        text = writer.render("Example", [])
        self.assertIn("UPROPERTY() TWeakObjectPtr<UObject> Target;", text)
        self.assertIn("uint8 PaddingBeforeName[20]", text)
        self.assertIn('BlueprintReadWrite, Category="Voyage") FName Name', text)
        self.assertIn('BlueprintReadOnly, Category="Voyage") int32 Count', text)
        self.assertIn("STRUCT_OFFSET(FRecord, Count) == 36 + 1 * (sizeof(FName) - 8)", text)

    def test_concrete_interface_event_and_self_reference_in_inventory(self):
        props = [Property("Parts", PropertyType("Map", arguments=(PropertyType("Object"),
                                                                  PropertyType("Int"))), 0, 1)]
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Item", "Object", Properties(props), 1, "/Script/Voyage"),
                 Schema("Fruit", "Object", Properties([]), 0, "/Script/Voyage")]
        mappings = Mappings({s.name: s for s in types}, {})
        profile = dict(schema=1, members=["Fruit.GetItem", "Item.Parts"])
        fn = dict(owner="Fruit", name="GetItem", access="public", native=True, blueprintCallable=True,
                  parameters=[], returnType="Object<Item>", static=False, flags="0x5c020c00", interface="HasItem")
        writer = _GraphHeader(mappings, profile, [fn], [("Item", "Parts", "Object", "Item")])
        text = writer.render("Example", ["Fruit"])
        self.assertIn("TMap<TObjectPtr<UItem>, int32> Parts;", text)
        self.assertIn("BlueprintPure, BlueprintNativeEvent", text)
        self.assertIn("virtual UItem* GetItem_Implementation() const", text)
        self.assertEqual(writer.function_type("Array<Object<Item>>"), "TArray<UItem*>")

    def test_const_map_return_and_delegate_come_from_registered_signature(self):
        props = Properties([Property("Updated", PropertyType("MulticastDelegate"), 0, 1)])
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Service", "Object", props, 1, "/Script/Voyage")]
        mappings = Mappings({s.name: s for s in types}, {})
        profile = dict(schema=1, members=["Service.Updated", "Service.GetPoints"])
        fn = dict(owner="Service", name="GetPoints", access="public", native=True, blueprintCallable=True,
                  parameters=[], returnType="Map<Str, Struct<Vector>>", returnConst=True, returnReference=True,
                  static=False, flags="0x50000000")
        arg = dict(name="Point", type="Struct<Vector>", const=True, out=True, reference=True)
        spec = dict(signature="decoded", returnType="void", parameters=[arg])

        def render():
            delegates = {"Service.Updated": ("PointDelegate", spec)}
            return _GraphHeader(mappings, profile, [fn], [], delegates).render("Example", ["Service"])

        text = render()
        self.assertIn("const TMap<FString, FVector>& GetPoints() const", text)
        self.assertIn("static const TMap<FString, FVector> Empty; return Empty;", text)
        self.assertIn("OneParam(FPointDelegate, const FVector&, Point)", text)
        fn["returnReference"] = False
        with self.assertRaisesRegex(ValueError, "return qualifiers"):
            render()
        fn["returnReference"] = True
        spec["parameters"] = []
        self.assertIn("DECLARE_DYNAMIC_MULTICAST_DELEGATE(FPointDelegate);", render())
        spec["signature"] = "unavailable"
        with self.assertRaisesRegex(ValueError, "delegate signature"):
            render()
        spec["signature"] = "decoded"
        del spec["parameters"]
        with self.assertRaisesRegex(ValueError, "delegate signature"):
            render()

    def test_native_interface_and_non_callable_override_have_distinct_owners(self):
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Interface", "Object", Properties([]), 0, "/Script/CoreUObject"),
                 Schema("HasLabel", "Interface", Properties([]), 0, "/Script/Voyage"),
                 Schema("Machine", "Object", Properties([]), 0, "/Script/Voyage")]
        mappings = Mappings({s.name: s for s in types}, {})
        profile = dict(schema=1, members=["HasLabel.Label", "Machine.Actions"])
        event = dict(access="public", native=True, static=False, signature="decoded",
                     parameters=[], returnType="Text", flags="0x08020c00")
        label = dict(event, owner="HasLabel", name="Label", blueprintCallable=True)
        actions = dict(event, owner="Machine", name="Actions", blueprintCallable=False)

        def render():
            evidence = ([label, actions], [], {}, {}, {"Machine": {"HasLabel"}})
            return render_selection(mappings, profile, evidence)[0]

        text = render()
        self.assertIn("UHasLabel : public UInterface", text)
        self.assertIn("UMachine : public UObject, public IHasLabel", text)
        self.assertNotIn("Label_Implementation", text)
        self.assertIn('UFUNCTION(BlueprintNativeEvent, Category="Voyage")\n    FText Actions();', text)
        self.assertIn("Actions_Implementation()", text)
        actions["flags"] = "0x08020c40"
        with self.assertRaisesRegex(ValueError, "Unsupported editor event"):
            render()

    def test_inherited_struct_preserves_base_fields_and_declaration_order(self):
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Rotator", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("AbilityData", None, Properties([
                    Property("Cooldown", PropertyType("Float"), 0, 1),
                    Property("Rotation", PropertyType("Struct", "Rotator"), 1, 1)]), 2, "/Script/Voyage"),
                 Schema("WeaponData", "AbilityData", Properties([
                    Property("Damage", PropertyType("Float"), 0, 1)]), 1, "/Script/Voyage")]
        mappings = Mappings({s.name: s for s in types}, {})
        profile = dict(schema=1, members=["WeaponData.Damage"])
        text, _ = render_selection(mappings, profile, ([], []))
        self.assertIn("struct FWeaponData : public FAbilityData", text)
        self.assertLess(text.index("struct FAbilityData"), text.index("struct FWeaponData"))
        self.assertEqual(text.count("float Cooldown"), 1)
        self.assertEqual(text.count("float Damage"), 1)
        self.assertIn("FRotator Rotation = FRotator::ZeroRotator", text)

    def test_named_struct_projects_only_selected_fields_with_single_cast_delegate(self):
        props = Properties([Property("Other", PropertyType("Object"), 0, 1),
                            Property("Trigger", PropertyType("Delegate"), 1, 1)])
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Action", None, props, 2, "/Script/Voyage")]
        mappings = Mappings({s.name: s for s in types}, {})
        profile = dict(schema=1, members=["Action", "Action.Trigger"], named=["Action"])
        spec = dict(signature="decoded", returnType="void", parameters=[])
        evidence = ([], [], {"Action.Trigger": ("Fire", spec)})
        text, _ = render_selection(mappings, profile, evidence)
        self.assertIn("DECLARE_DYNAMIC_DELEGATE(FFire);", text)
        self.assertIn("FFire Trigger;", text)
        self.assertNotIn(" Other;", text)
        result = dict(name="Label", type="Text", const=False, out=True, reference=False)
        spec["parameters"] = [result]
        text, _ = render_selection(mappings, profile, evidence)
        self.assertIn("DECLARE_DYNAMIC_DELEGATE_OneParam(FFire, FText&, Label);", text)
        result["type"] = "Map<Str, Int>"
        with self.assertRaisesRegex(ValueError, "Unsupported delegate parameter"):
            render_selection(mappings, profile, evidence)
        with self.assertRaisesRegex(ValueError, "Select fields"):
            render_selection(mappings, dict(profile, members=["Action"]), evidence)

    def test_graph_subclass_reuses_item_mirror_without_redeclaring_parent(self):
        types = [Schema("Object", None, Properties([]), 0, "/Script/CoreUObject"),
                 Schema("Item", "Object", Properties([]), 0, "/Script/Voyage"),
                 Schema("Cable", "Item", Properties([]), 0, "/Script/Voyage")]
        mappings = Mappings({s.name: s for s in types}, {})
        profile = dict(schema=1, members=["Cable"])
        text, _ = render_selection(mappings, profile, ([], []), supplied={"Item"})
        self.assertIn('#include "VoyageItemMirrors.h"', text)
        self.assertIn("UCable : public UItem", text)
        self.assertNotIn("UItem : public", text)
        with self.assertRaisesRegex(ValueError, "Already generated"):
            render_selection(mappings, dict(profile, members=["Item"]), ([], []), supplied={"Item"})
