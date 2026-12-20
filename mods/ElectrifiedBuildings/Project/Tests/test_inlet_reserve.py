"""Check who owns each inlet's capacity and electricity expiry settings."""

import unreal

from tools.voyage_tools.testing import EditorTestCase, blueprint_class, set_inputs


power = unreal.ModuleResourceType.ELECTRICITY
oil = unreal.ModuleResourceType.OIL


def inlet(capacity, expiring):
    module = unreal.new_object(unreal.VoyageCustomModuleComponent)
    module.set_editor_property("MaxResources", {power: capacity, oil: 90.0})
    module.set_editor_property("ActiveFlowResources", {power, oil} if expiring else {oil})
    return module


class InletReserve(EditorTestCase):
    def setUp(self):
        self.manager = self.spawn(blueprint_class("/Game/Mods/ElectrifiedBuildings/ModActor"))

    def assert_inlet(self, module, capacity, expiring):
        self.assertEqual(dict(module.get_editor_property("MaxResources")), {power: capacity, oil: 90.0})
        self.assertEqual(set(module.get_editor_property("ActiveFlowResources")), {power, oil} if expiring else {oil})

    def test_disabled_reserve_leaves_capacity_and_expiry_alone(self):
        set_inputs(self.manager, BatteryCapacityWh=0.0)
        module = inlet(30.0, expiring=True)
        self.manager.call_method("ConfigureInletStorage", (module,))
        self.assert_inlet(module, 30.0, expiring=True)

    def test_rediscovery_preserves_original_settings_per_inlet(self):
        set_inputs(self.manager, BatteryCapacityWh=200.0)
        first = inlet(30.0, expiring=True)
        second = inlet(60.0, expiring=False)
        # Several controls can resolve to the same inlet.
        for visit, module in [("first", first), ("second", second), ("first again", first)]:
            with self.subTest(visit=visit):
                self.manager.call_method("ConfigureInletStorage", (module,))
                self.assert_inlet(module, 200.0, expiring=False)

        self.manager.call_method("RestoreInletSettings")
        self.assert_inlet(first, 30.0, expiring=True)
        self.assert_inlet(second, 60.0, expiring=False)

    def test_later_capacity_change_survives_cleanup_but_expiry_is_restored(self):
        set_inputs(self.manager, BatteryCapacityWh=200.0)
        module = inlet(30.0, expiring=True)
        self.manager.call_method("ConfigureInletStorage", (module,))
        self.assert_inlet(module, 200.0, expiring=False)
        module.set_editor_property("MaxResources", {power: 350.0, oil: 90.0})

        self.manager.call_method("RestoreInletSettings")
        self.assert_inlet(module, 350.0, expiring=True)
