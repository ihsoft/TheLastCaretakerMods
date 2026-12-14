"""USMAP serialization and native editor contracts, without a game or .NET."""

import unittest

from .. import Mappings, NativeStubs
from ..inspection import InspectedAsset
from ..reflection import Properties, Property, PropertyType, Schema


class ReflectionTests(unittest.TestCase):
    def test_invalid_ancestry_does_not_block_unrelated_class_queries(self):
        types = [Schema(name, base, Properties([]), 0) for name, base in
                 [("Object", None), ("Actor", "Object"), ("Hud", "Hud")]]
        mappings = Mappings({s.name: s for s in types}, {})
        self.assertIn("Actor", mappings.classes)
        self.assertNotIn("Hud", mappings.classes)
        with self.assertRaisesRegex(ValueError, "Cyclic inheritance"):
            list(mappings.lineage("Hud"))

    def test_reviewed_layout_preserves_enum_names_array_slots_and_field_owner(self):
        # The Inspector's human-readable output loses the enum inside this map.
        mappings = Mappings.for_build("27024100")
        fields = mappings.classes["ModulesConnectCable"].properties
        key, value = fields["ResourceFlowColors"].type.arguments
        self.assertEqual((key.name, value.name), ("EModuleResourceType", "LinearColor"))
        self.assertEqual(mappings.enums[key.name][15], "Mooring")
        self.assertEqual(fields["SpawnedAttachments"].array_size, 2)
        self.assertEqual(fields["SocketFreeMesh"].index, fields["SpawnedAttachments"].index + 2)
        owner, prop = mappings.find_property("VoyageModuleSocketViewComponent", "IntegratedCableLength")
        self.assertEqual((owner.name, prop.type.kind), ("ModuleSocketComponent", "Float"))
        self.assertNotIn("ModuleSocketIOData", mappings.classes)


class StubTests(unittest.TestCase):
    def setUp(self):
        def schema(name, base, *fields):
            props = Properties([Property(k, PropertyType("Object"), i, 1) for i, k in enumerate(fields)])
            return Schema(name, base, props, len(fields))

        types = [schema("Object", None), schema("Actor", "Object", "RootComponent"),
                 schema("ActorComponent", "Object"), schema("SceneComponent", "ActorComponent"),
                 schema("SphereComponent", "SceneComponent"), schema("Vehicle", "Actor", "Body"),
                 schema("Boat", "Vehicle", "Sensor")]
        self.mappings = Mappings({s.name: s for s in types}, {})
        self.plan = {"blueprints": {
            "/Game/Base": dict(parent="/Script/Voyage.Boat", nodes=[]),
            "/Game/Child": dict(parent="/Game/Base.Base_C", nodes=[]),
        }}

    def asset(self, name, kind="SphereComponent"):
        cdo = f"Default__{name}_C"
        body = dict(ObjectName=f"SceneComponent'{cdo}:Body'")
        sensor = dict(ObjectName=f"{kind}'{cdo}:Sensor'")
        return InspectedAsset("/Game/" + name, [
            dict(Name=cdo, Flags="RF_ClassDefaultObject", Properties=dict(Body=body, RootComponent=body, Sensor=sensor)),
            dict(Name="Body", Type="SceneComponent", Flags="RF_DefaultSubObject"),
            dict(Name="Sensor", Type=kind, Flags="RF_DefaultSubObject", Properties=dict(AttachParent=body)),
        ])

    def generate(self, child):
        assets = {"/Game/Base": self.asset("Base"), "/Game/Child": child}
        return NativeStubs.from_import(self.mappings, self.plan, assets)

    def test_shared_component_is_created_once_by_its_declaring_base(self):
        stub = self.generate(self.asset("Child"))
        self.assertEqual(stub.source.count("CreateDefaultSubobject<USceneComponent>"), 1)
        self.assertIn("SetRootComponent(Body)", stub.source.split("AVehicle::AVehicle()")[1].split("}")[0])
        self.assertIn("Sensor->SetupAttachment(Body)", stub.source.split("ABoat::ABoat()")[1].split("}")[0])
        self.assertIn("TObjectPtr<USphereComponent> Sensor;", stub.header)

    def test_conflicting_live_object_types_cannot_silently_pick_a_declaration(self):
        with self.assertRaisesRegex(ValueError, "Ambiguous object type for Boat.Sensor"):
            self.generate(self.asset("Child", "SceneComponent"))
