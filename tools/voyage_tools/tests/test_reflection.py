"""USMAP serialization and native editor contracts, without a game or .NET."""

from struct import pack
import unittest

from .. import Mappings, NativeStubs
from ..inspection import InspectedAsset
from ..reflection import Properties, Property, PropertyType, Schema, _Reader


class ReflectionTests(unittest.TestCase):
    def test_extensions_preserve_aliases_and_pair_flags_by_serialized_position(self):
        names = [b"E", b"A", b"B", b"Data", b"X", b"Y", b"/Script/Test", b"/Game/B"]
        body = pack("<I", len(names)) + b"".join(pack("<H", len(n)) + n for n in names)
        body += pack("<IIHqIqI", 1, 0, 2, -1, 1, -1, 2)
        body += pack("<IIiHH", 2, 3, -1, 3, 2)
        # X follows Y in slot order, but precedes it in the EATR table.
        body += pack("<HBIBHBIB", 2, 1, 4, 2, 0, 2, 5, 2)
        body += pack("<IiHH", 3, -1, 0, 0)
        paths = pack("<BIIIII", 0, 1, 6, 2, 6, 7)
        attrs = pack("<BIIIBIIQQBII", 0, 1, 3, 2, 1, 5, 2, 1 << 63, 7, 2, 9, 0)
        body += pack("<4sBI4sI", b"CEXT", 0, 2, b"PPTH", len(paths)) + paths
        body += pack("<4sI", b"EATR", len(attrs)) + attrs

        def parse(payload):
            return _Reader(pack("<HBiBII", 0x30C4, 4, 0, 0, len(payload), len(payload)) + payload).parse()

        result = parse(body)
        enum, = result.enum_definitions
        self.assertEqual(enum.entries, ((-1, "A"), (-1, "B")))
        self.assertEqual((enum.package, enum.flags), ("/Script/Test", 3))
        self.assertEqual(result.enums["E"][-1], "B")
        first, second = result.schemas
        self.assertEqual((first.package, first.kind, first.flags), ("/Script/Test", 1, 5))
        self.assertEqual(first.properties["X"].flags, 1 << 63)
        self.assertEqual(first.properties["Y"].flags, 7)
        self.assertEqual((second.package, second.kind, second.flags), ("/Game/B", 2, 9))
        self.assertIs(result.types["Data"], second)
        for invalid in (body[:-1], body + b"x", body.replace(b"EATR", b"PPTH"),
                        body.replace(paths, pack("<BI", 0, 2) + paths[5:])):
            with self.assertRaises(ValueError):
                parse(invalid)

    def test_inherited_methods_follow_registrations_and_reject_incomplete_signatures(self):
        from ..inherited_stubs import generate

        setter = dict(owner="Vehicle", name="SetSpeed", flags="0x4020401", native=True,
                      static=False, access="public", blueprintCallable=True, signature="decoded",
                      parameters=[dict(type="Float", name="Speed", out=False, reference=False,
                                       const=False)], returnType="void")
        event = dict(setter, name="GetActions", flags="0x8020c00", blueprintCallable=False,
                     parameters=[], returnType="Array<Struct<Action>>")
        methods = ["Vehicle.SetSpeed", "Vehicle.GetActions"]
        types = [Schema("Object", None, Properties([]), 0), Schema("Vehicle", "Object", Properties([]), 0),
                 Schema("Action", None, Properties([Property("Button", PropertyType("Object"), 0, 1, 5),
                                                    Property("Callback", PropertyType("Delegate"), 1, 1)]), 2)]
        mappings = Mappings({s.name: s for s in types}, {})
        profile = dict(methods=methods, blueprintFields=["Action.Button"])
        targets = [("Action", "Button", "Object", "Object")]

        def render(*rows):
            return generate(mappings, None, [], profile, functions=[event, *rows], targets=targets).header

        text = render(setter)
        self.assertIn("void SetSpeed(float Speed)", text)
        self.assertIn("virtual TArray<FAction> GetActions_Implementation()", text)
        self.assertIn("USTRUCT(BlueprintType)", text)
        self.assertIn("TObjectPtr<UObject> Button", text)
        self.assertNotIn("Callback", text)
        self.assertEqual(mappings.types["Action"].slots, 2)
        self.assertIn("void SetSpeed(int32 Count)", render(dict(setter, parameters=[
            dict(setter["parameters"][0], type="Int", name="Count")])))
        for bad in ([], [dict(setter, signature="partial")], [dict(setter, access="private")],
                    [dict(setter, owner="Other")], [setter, setter]):
            with self.assertRaises(ValueError):
                render(*bad)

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

    def test_inherited_defaults_use_object_names_for_creation_and_members_for_attachments(self):
        from unittest.mock import Mock
        from ..inherited_stubs import generate

        asset = self.asset("Base")
        cdo, body, sensor = asset.objects
        cdo["Type"] = "Base_C"
        body["Name"] = "VehicleMesh"
        cdo["Properties"]["Body"]["ObjectName"] = "SceneComponent'Default__Base_C:VehicleMesh'"
        for obj in (body, sensor):
            obj["Outer"] = dict(ObjectName="Base_C'Default__Base_C'")
        asset.objects.extend([
            dict(Type="BlueprintGeneratedClass",
                 SuperStruct=dict(ObjectName="Class'Boat'", ObjectPath="/Script/Voyage")),
            dict(Type="OtherComponent", Name="Nested", Flags="RF_DefaultSubObject",
                 Outer=dict(ObjectName="Actor'SomeOtherActor'")),
        ])
        reader = Mock()
        reader.load.return_value = asset
        reader.export_classes.return_value = set()
        stub = generate(self.mappings, reader, [asset.package], {})
        self.assertIn('Body = CreateDefaultSubobject<USceneComponent>(TEXT("VehicleMesh"))', stub.source)
        self.assertIn("SetupAttachment(CastChecked<USceneComponent>(Body))", stub.source)
        self.assertIn('#include "Components/SphereComponent.h"', stub.header)
        self.assertNotIn("Nested", stub.source)
        with self.assertRaisesRegex(ValueError, "Unresolved inherited"):
            generate(self.mappings, reader, [asset.package], {"blueprintFields": ["Boat.Missing"]})
