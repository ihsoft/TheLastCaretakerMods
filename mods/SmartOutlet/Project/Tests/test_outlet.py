"""Exercise compiled decisions and changes to real editor objects."""
import unittest

import unreal

from tools.voyage_tools.testing import EditorTestCase, blueprint_class, set_inputs


normal = unreal.ModuleSocketType.ST_ANY
inlet = unreal.ModuleSocketType.ST_INPUT
outlet = unreal.ModuleSocketType.ST_OUTPUT


def rule(mode):
    obj = unreal.new_object(blueprint_class("/Game/Mods/SmartOutlet/Settings/BP_OutletRule"))
    set_inputs(obj, IsInput=mode == inlet, Direction=mode, LowFraction=.25, HighFraction=.875)
    return obj


class StorageProfiles(EditorTestCase):
    def load_profile(self, input_threshold):
        # Use an available Blueprint actor as the storage class for the profile lookup.
        self.write_ini("Paks/LogicMods/SmartOutlet.ini", f"""
            [BP_OutletController.BP_OutletController_C:Input]
            EnablePortAtPercent={input_threshold}
            DisablePortAtPercent=75
            GlowMaterialSlot=3
            [BP_OutletController.BP_OutletController_C:Output]
            EnablePortAtPercent=87.5
            DisablePortAtPercent=12.5
            GlowMaterialSlot=-1
        """)
        manager = self.spawn(blueprint_class("/Game/Mods/SmartOutlet/ModActor"))
        storage = self.spawn(blueprint_class("/Game/Mods/SmartOutlet/BP_OutletController"))
        manager.call_method("LoadSettings")
        return manager.call_method("GetStorageProfile", (storage,))

    def test_each_direction_uses_its_own_section_and_normalizes_percentages(self):
        profile = self.load_profile(25)
        for field, expected in [("InputRule", (True, .25, .75, 3)), ("OutputRule", (False, .125, .875, -1))]:
            with self.subTest(field=field):
                config = profile.get_editor_property(field)
                self.assertIsNotNone(config)
                actual = tuple(config.get_editor_property(key) for key in
                               ("IsInput", "LowFraction", "HighFraction", "GlowMaterialSlot"))
                self.assertEqual(actual, expected)

    def test_reversed_input_thresholds_leave_output_available(self):
        profile = self.load_profile(95)
        self.assertIsNone(profile.get_editor_property("InputRule"))
        self.assertIsNotNone(profile.get_editor_property("OutputRule"))
        self.assertTrue(profile.get_editor_property("HasModes"))


class Switching(unittest.TestCase):
    def test_boundaries_crossings_and_previous_state(self):
        for mode, at_low, at_high in [(inlet, True, False), (outlet, False, True)]:
            config = rule(mode)
            for fill, previous, expected in [
                (.1, at_high, at_low), (.25, at_high, at_low),
                (.5, True, True), (.5, False, False),
                (.875, at_low, at_high), (.95, at_low, at_high),
            ]:
                with self.subTest(mode=mode, fill=fill, previous=previous, expected=expected):
                    self.assertEqual(config.call_method("ShouldEnable", (fill, previous)), expected)


class SocketMemory(EditorTestCase):
    def setUp(self):
        self.storage = self.spawn(unreal.VoyageModuleActor)
        self.profile = unreal.new_object(blueprint_class("/Game/Mods/SmartOutlet/Settings/BP_StorageProfile"))
        set_inputs(self.profile, InputRule=rule(inlet), OutputRule=rule(outlet))

    def controller(self, socket):
        obj = self.spawn(blueprint_class("/Game/Mods/SmartOutlet/BP_OutletController"))
        set_inputs(obj, Profile=self.profile, Storage=self.storage, SocketName=socket)
        obj.call_method("RestoreMode")
        return obj

    def test_cycle_skips_removed_modes_and_restores_normal(self):
        first = self.controller("PortA")
        for current, following in [(normal, inlet), (inlet, outlet), (outlet, normal)]:
            with self.subTest(current=current):
                set_inputs(first, Mode=current)
                self.assertEqual(first.call_method("GetNextMode"), following)
        set_inputs(first, Mode=inlet)
        first.call_method("RememberMode")
        self.assertEqual(self.controller("PortA").get_editor_property("Mode"), inlet)
        set_inputs(self.profile, InputRule=None)
        restored = self.controller("PortA")
        self.assertEqual(restored.get_editor_property("Mode"), normal)
        self.assertEqual(restored.call_method("GetNextMode"), outlet)
        set_inputs(self.profile, OutputRule=None)
        self.assertEqual(restored.call_method("GetNextMode"), normal)

    def test_close_and_reopen_survive_recreation_without_closing_the_neighbor(self):
        self.storage.set_editor_property("tags", ["Unrelated"])
        first = self.controller("PortA")
        set_inputs(first, Mode=outlet)
        first.call_method("RememberMode")
        config = self.profile.get_editor_property("OutputRule")
        set_inputs(first, Rule=config)
        first.call_method("RestoreLatch")
        set_inputs(first, Enabled=False)
        first.call_method("RememberLatch")

        neighbor = self.controller("PortB")
        self.assertEqual(neighbor.get_editor_property("Mode"), normal)
        set_inputs(neighbor, Mode=outlet)
        neighbor.call_method("RememberMode")
        set_inputs(neighbor, Rule=config)
        neighbor.call_method("RestoreLatch")
        self.assertTrue(neighbor.get_editor_property("Enabled"))
        neighbor.call_method("RememberLatch")

        restored = self.controller("PortA")
        self.assertEqual(restored.get_editor_property("Mode"), outlet)
        set_inputs(restored, Rule=config)
        restored.call_method("RestoreLatch")
        self.assertFalse(restored.get_editor_property("Enabled"))

        set_inputs(restored, Enabled=True)
        restored.call_method("RememberLatch")
        reopened = self.controller("PortA")
        set_inputs(reopened, Rule=config, Enabled=False)
        reopened.call_method("RestoreLatch")
        self.assertTrue(reopened.get_editor_property("Enabled"))
        self.assertIn("Unrelated", [str(tag) for tag in self.storage.get_editor_property("tags")])


class PortLimits(EditorTestCase):
    def controlled_port(self, mode):
        controller = self.spawn(blueprint_class("/Game/Mods/SmartOutlet/BP_OutletController"))
        port = unreal.new_object(unreal.VoyageModuleSocketViewComponent)
        data = port.get_editor_property("Port")
        data.type = normal
        data.bandwidth = unreal.ModuleSocketBandwidth(input=42, output=73, item_bandwidth_in_kg=9)
        port.set_editor_property("Port", data)
        set_inputs(controller, Port=port, Module=unreal.new_object(unreal.VoyageModuleComponent),
                   Mode=mode, Rule=rule(mode))
        controller.call_method("CapturePortSettings")
        set_inputs(controller, OwnsPort=True, Initialized=True)
        return controller, port

    def test_only_selected_direction_reopens_and_normal_restores_both(self):
        for mode, limits in [(inlet, (42, 0)), (outlet, (0, 73))]:
            with self.subTest(mode=mode):
                controller, port = self.controlled_port(mode)
                for step, enabled, expected in [
                    ("open", True, limits), ("close", False, (0, 0)), ("reopen", True, limits)
                ]:
                    set_inputs(controller, Enabled=enabled)
                    controller.call_method("ApplyState")
                    self.assert_port(port, mode, expected, step)
                controller.call_method("ReleasePort")
                self.assert_port(port, normal, (42, 73), "return to normal")

    def assert_port(self, port, mode, limits, step):
        data = port.get_editor_property("Port")
        self.assertEqual(data.type, mode, step)
        self.assertEqual((data.bandwidth.input, data.bandwidth.output), limits, step)
        self.assertEqual(data.bandwidth.item_bandwidth_in_kg, 9, step)


class Research(EditorTestCase):
    def setUp(self):
        self.manager = self.spawn(blueprint_class("/Game/Mods/SmartOutlet/ModActor"))
        self.skill = unreal.new_object(unreal.VoyageSkill)
        self.parent = unreal.new_object(unreal.VoyageSkill)
        data = self.skill.get_editor_property("Unlock")
        data.unlock_method, data.requirement = unreal.VoyageSkillUnlockMethod.NEVER, 30
        data.cost, data.parent_skill = 2, self.parent
        self.skill.set_editor_property("Unlock", data)

    def test_repeated_apply_preserves_cost_parent_and_original_unlock(self):
        for _ in range(2):
            self.manager.call_method("ApplyResearchTier", (self.skill,))
        applied = self.skill.get_editor_property("Unlock")
        self.assertEqual((applied.unlock_method, applied.requirement), (unreal.VoyageSkillUnlockMethod.TIER, 11))
        self.assertEqual((applied.cost, applied.parent_skill), (2, self.parent))
        self.manager.call_method("RestoreResearchTier")
        restored = self.skill.get_editor_property("Unlock")
        self.assertEqual((restored.unlock_method, restored.requirement), (unreal.VoyageSkillUnlockMethod.NEVER, 30))

    def test_later_change_by_another_owner_wins(self):
        self.manager.call_method("ApplyResearchTier", (self.skill,))
        data = self.skill.get_editor_property("Unlock")
        data.requirement = 7
        self.skill.set_editor_property("Unlock", data)
        self.manager.call_method("RestoreResearchTier")
        self.assertEqual(self.skill.get_editor_property("Unlock").requirement, 7)
