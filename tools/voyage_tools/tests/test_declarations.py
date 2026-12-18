"""Editor mirrors selected by authored graph needs, independent of stock Blueprint imports."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from .. import declaration_pruning, declarations, editor_reflection
from ..graph_declarations import _GraphHeader
from ..reflection import Mappings, Properties, Property, PropertyType, Schema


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

    def test_explicit_refresh_repairs_generated_body_without_rewriting_current_files(self):
        with patch.object(declarations, "generate_header", return_value="#pragma once\n"):
            declarations.declare(self.project, "Panel.Battery")
            expected = self.header.read_bytes()
            self.header.write_bytes(expected.removesuffix(b"#pragma once\n"))
            preview = declarations.declare(self.project, preview=True)
            self.assertEqual(Path(preview["preview"]).read_bytes(), expected)
            self.assertNotEqual(self.header.read_bytes(), expected)
            self.assertEqual(declarations.declare(self.project)["changed"], [declarations.HEADER.as_posix()])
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
        with self.assertRaisesRegex(ValueError, "delegate signature"):
            render()
