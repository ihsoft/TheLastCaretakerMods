"""Exercise the two decisions that precede inventory and display changes."""
import unreal

from tools.voyage_tools.testing import EditorTestCase, blueprint_class


BOX = "/Game/Blueprints/Interactives/Containers/BP_Inventory_PlayerBox"


class Containers(EditorTestCase):
    def setUp(self):
        self.manager = self.spawn(blueprint_class("/Game/Mods/ContainerLidLabel/ModActor"))
        self.boxes = {
            "Small": unreal.get_default_object(blueprint_class(BOX + "_Small")),
            "Medium": unreal.get_default_object(blueprint_class(BOX)),
            "Large": unreal.get_default_object(blueprint_class(BOX + "_Large")),
        }

    def test_only_the_exact_box_class_matches(self):
        # Small derives from Medium. An inheritance check would select both.
        types = unreal.get_default_object(blueprint_class("/Game/Mods/ContainerLidLabel/BFL_ContainerTypes"))
        for expected, actor in [*self.boxes.items(), (None, self.manager)]:
            with self.subTest(container=expected):
                matches = [size for size in self.boxes if types.call_method("Is" + size, (actor, self.manager))]
                self.assertEqual(matches, [expected] if expected else [])

    def test_each_size_uses_its_capacity_from_the_ini(self):
        # Distinct, deliberately out of order and different from the class defaults.
        self.write_ini("Paks/LogicMods/ContainerLidLabel.ini", """
            SmallContainerMaxWeightKg=123.5
            MediumContainerMaxWeightKg=37
            LargeContainerMaxWeightKg=88.25
        """)
        self.manager.call_method("InitializeSettings")
        for size, expected in [("Small", 123.5), ("Medium", 37.0), ("Large", 88.25)]:
            with self.subTest(container=size):
                self.assertEqual(self.manager.call_method("GetConfiguredWeight", (self.boxes[size],)), expected)
