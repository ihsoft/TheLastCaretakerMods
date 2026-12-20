"""A weak array can compile successfully with an incompatible element read."""
import unittest

import unreal

from tools.voyage_tools.testing import blueprint_class


class OwnedActors(unittest.TestCase):
    def test_weak_references_preserve_identity_across_a_null_slot(self):
        manager = unreal.get_default_object(blueprint_class("/Game/Mods/ElectrifiedBoat/ModActor"))
        component = unreal.new_object(unreal.VoyageLevelInstanceComponent)
        actors = [unreal.get_default_object(unreal.Actor), None, unreal.get_default_object(unreal.VoyageBoatPawn)]
        component.set_editor_property("OwnedActors", actors)
        for index, expected in enumerate(actors):
            with self.subTest(index=index):
                self.assertEqual(manager.call_method("ReadOwnedActorAt", (component, index)), expected)
