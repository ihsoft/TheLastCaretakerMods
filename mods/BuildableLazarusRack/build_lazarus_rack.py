"""Build the researchable compact Lazarus Rack from the project and stock data."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

MOD = Path(__file__).resolve().parent
TOOLS = MOD.parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
from run_powershell import run_windows_powershell
from unreal_coordination import engine_slot

ITEM = "/Game/Data/Assets/Modules/DA_Item_Module_LazarusRack_Location_Only"
SKILL = "/Game/Data/Assets/Skill/Modules/DA_Skill_Engineering_Lazarus_Rack"
PARTS = "/Game/Data/Assets/Parts/DA_Part_"
BUILD_COMPONENTS = {
    "AlloyFrame": 8, "ConduitWiring": 4, "CoolingSystem": 2,
    "CoolingRadiator": 2, "CompressionPump": 1, "LogicChip": 1,
    "ConnectorPorts": 2,
}
REPAIR_COMPONENTS = {
    "AlloyFrame": 2, "ConduitWiring": 1, "CoolingSystem": 1,
    "CoolingRadiator": 1, "CompressionPump": 1, "LogicChip": 1,
    "ConnectorPorts": 1,
}
HORN = "/Game/Data/Assets/Items/DA_Item_HornBuildable"
ICON = "/Game/Mods/BuildableLazarusRack/T_LazarusRackIcon"
CHAMBER = "/Game/Mods/BuildableLazarusRack/BP_LazarusSeedChamber"
SCREEN = "/Game/Mods/BuildableLazarusRack/WBP_SeedStorageScreen"
MESH = "/Game/Mods/BuildableLazarusRack/SM_CompactLazarusRack"
FLUID = "/Game/Mods/BuildableLazarusRack/M_PodSupportFluid"
COOKED_PACKAGES = (ICON, MESH, FLUID, SCREEN, CHAMBER)
PATCHED_PACKAGES = (SKILL, ITEM)
POD_MIST = "/Game/AssetSets/Modules/HumanGrowPod/Particles/PS_LazarusPod"
FACILITY_RACK = "/Game/Blueprints/Modules/Utility/HumanGrowing/BP_Module_Lazarus_Rack"
GENERATOR = "/Game/Blueprints/Fabrication/BP_CraftingLocationGenerator_Default"
GENERATOR_CLASS = "BP_CraftingLocationGenerator_Default_C"
PLACEMENT_RANGE_CM = 2000.0
RESEARCH_TIER = 21
CRAFT_TIME_SECONDS = 10.0
DISMANTLE_DURATION_SECONDS = 5.0
DESCRIPTION_NAMESPACE = "BuildableLazarusRack"
DESCRIPTION_KEY = "SeedStorageDescription"
DESCRIPTION = (
    "Reproducing the Lazarus Rack's growth systems proved unsuccessful. "
    "Refrigeration was more cooperative.\n\n"
    "Preserves the Human Seed inside a docked Lazarus Pod while supplied with "
    "electricity and water. Cannot grow humans."
)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def write(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def ps_value(value):
    if isinstance(value, (tuple, list)):
        return "@(" + ",".join(map(ps_value, value)) + ")"
    return "'" + str(value).replace("'", "''") + "'"


def pipeline(name, **params):
    """Collect structured output from the public scripts and module functions."""
    command = "& " + ps_value(TOOLS / name) if name.endswith(".ps1") else name
    for key, value in params.items():
        if value is True:
            command += f" -{key}"
        elif value is not False and value is not None:
            command += f" -{key} {ps_value(value)}"
    with TemporaryDirectory() as temp:
        result = Path(temp) / "result.json"
        script = (f"$ErrorActionPreference='Stop'\nImport-Module {ps_value(TOOLS / 'VoyageModPipeline.psm1')}\n"
                  f"$result = {command}\n"
                  f"[IO.File]::WriteAllText({ps_value(result)}, (ConvertTo-Json -InputObject $result -Depth 16))")
        if run_windows_powershell(["-Command", script]):
            raise RuntimeError(f"{name} failed")
        output = result.read_text(encoding="utf-8-sig")
        return json.loads(output) if output else None


def require(condition, message):
    if not condition:
        raise ValueError(message)


def short_name(package):
    return package.rsplit("/", 1)[1]


def import_pair(asset, index, package, expected_class):
    imports = asset["Imports"]
    require(-len(imports) <= index < 0, "Expected an external object")
    obj = imports[-index - 1]
    outer_index = obj["OuterIndex"]
    require(-len(imports) <= outer_index < 0, "Expected a package import")
    outer = imports[-outer_index - 1]
    require((obj["ObjectName"], obj["ClassName"], outer["ObjectName"], outer["ClassName"]) ==
            (short_name(package), expected_class, package, "Package"), "Unexpected stock import")
    return outer, obj


def set_import_name(record, name):
    # Preserve the extraction tool's UE5 import representation.
    require(record["PackageName"] in ("None", record["ObjectName"]), "Unexpected import package name")
    if record["PackageName"] != "None":
        record["PackageName"] = name
    record["ObjectName"] = name


def replace_icon(asset, field, original):
    package, texture = import_pair(asset, field["Value"], original, "Texture2D")
    set_import_name(package, ICON)
    set_import_name(texture, short_name(ICON))
    asset["NameMap"].extend([ICON, short_name(ICON)])


def add_placement_generator(asset, item, fields):
    """Give this item an instanced default generator with a longer camera trace."""
    require("CraftingLocationGenerator" not in fields, "Review stock placement generator")
    imports = asset["Imports"]
    package, texture = import_pair(asset, fields["Icon"]["Value"], ICON, "Texture2D")
    package = deepcopy(package)
    set_import_name(package, GENERATOR)
    imports.append(package)
    outer = -len(imports)

    def add_import(name, class_package, class_name):
        record = deepcopy(texture)
        set_import_name(record, name)
        record.update(OuterIndex=outer, ClassPackage=class_package, ClassName=class_name)
        imports.append(record)
        return -len(imports)

    cls = add_import(GENERATOR_CLASS, "/Script/Engine", "BlueprintGeneratedClass")
    template_name = "Default__" + GENERATOR_CLASS
    template = add_import(template_name, GENERATOR, GENERATOR_CLASS)
    asset["NameMap"].extend([GENERATOR, GENERATOR_CLASS, template_name, "BlueprintGeneratedClass"])
    distance = dict(fields["Weight"], Name="MaxRange", Value=PLACEMENT_RANGE_CM)
    distance["$type"] = "UAssetAPI.PropertyTypes.Objects.DoublePropertyData, UAssetAPI"
    generator = dict(item, Data=[distance], ObjectName=GENERATOR_CLASS + "_0", OuterIndex=1,
                     ClassIndex=cls, TemplateIndex=template, bIsAsset=False,
                     ObjectFlags="RF_Public, RF_Transactional", CreateBeforeSerializationDependencies=[],
                     SerializationBeforeCreateDependencies=[cls, template], CreateBeforeCreateDependencies=[1])
    asset["Exports"].append(generator)
    asset["DependsMap"].append([])
    item["CreateBeforeSerializationDependencies"].append(2)
    item["Data"].append(dict(fields["Icon"], Name="CraftingLocationGenerator", Value=2))


def patch_skill(asset, export, fields):
    unlock = {field["Name"]: field for field in fields["Unlock"]["Value"]}
    require(unlock["UnlockMethod"]["Value"] == "Never" and unlock["Cost"]["Value"] == 4
            and unlock["Requirement"]["Value"] == 30, "Unexpected stock research conditions")
    unlock["UnlockMethod"]["Value"] = "Tier"
    unlock["Requirement"]["Value"] = RESEARCH_TIER
    grant, = fields["Items"]["Value"]
    package, obj = import_pair(asset, grant["Value"], HORN, "VoyageItem")
    require(grant["Value"] in export["CreateBeforeSerializationDependencies"], "Missing item preload")
    set_import_name(package, ITEM)
    set_import_name(obj, short_name(ITEM))
    asset["NameMap"].extend([ITEM, short_name(ITEM)])


def patch_description(export, fields):
    description = fields.get("Description")
    if description is None:
        description = deepcopy(fields["Name"])
        export["Data"].append(description)
    require(description["$type"] == "UAssetAPI.PropertyTypes.Objects.TextPropertyData, UAssetAPI"
            and description["HistoryType"] in ("Base", "StringTableEntry"),
            "Review the stock description text representation")
    # Own the text identity: the stock localization key still describes human growth.
    description.pop("TableId", None)
    description.update(Name="Description", Flags=0, HistoryType="Base", IsZero=False,
                       Namespace=DESCRIPTION_NAMESPACE, Value=DESCRIPTION_KEY,
                       CultureInvariantString=DESCRIPTION)


def patch_item(asset, export, fields):
    for name, seconds in (("CraftTime", CRAFT_TIME_SECONDS),
                          ("DismantleDuration", DISMANTLE_DURATION_SECONDS)):
        if name not in fields:
            fields[name] = deepcopy(fields["RepairDuration"])
            fields[name]["Name"] = name
            export["Data"].append(fields[name])
        require(fields[name]["$type"] == "UAssetAPI.PropertyTypes.Objects.FloatPropertyData, UAssetAPI",
                f"Unexpected {name} property type")
        fields[name].update(Value=seconds, IsZero=False)
    if "bIsDismantlable" in fields:
        fields["bIsDismantlable"]["Value"] = True
    else:
        dismantlable = deepcopy(fields["bIsRepairable"])
        dismantlable.update(Name="bIsDismantlable", Value=True)
        export["Data"].append(dismantlable)
    actor_path = fields["DroppedActor"]["Value"]["AssetPath"]
    require((actor_path["PackageName"], actor_path["AssetName"]) ==
            (FACILITY_RACK, short_name(FACILITY_RACK) + "_C"), "Review stock rack spawn class")
    # Zen exposes only the export-name prefix to soft paths in the payload.
    # These two names belong exclusively to DroppedActor in the stock item.
    names = asset["NameMap"]
    for key, new_name in (("PackageName", CHAMBER), ("AssetName", short_name(CHAMBER) + "_C")):
        old_name = actor_path[key]
        index = names.index(old_name)
        require(names.count(old_name) == 1 and index < asset["NamesReferencedFromExportDataCount"],
                "Review the stock item soft class name slots")
        names[index] = new_name
        actor_path[key] = new_name
    require("Components" not in fields, "The stock rack already defines a recipe")
    repair = fields["RepairComponents"]
    key, count = repair["Value"][0]
    material = "/Game/Data/Assets/Materials/DA_Material_CarbonFiber"
    material_package, material_object = import_pair(asset, key["Value"], material, "VoyageItemMaterial")
    imports = asset["Imports"]
    part_indices = {}
    asset["NameMap"].append("VoyageItemPart")
    for part in dict.fromkeys([*BUILD_COMPONENTS, *REPAIR_COMPONENTS]):
        path = PARTS + part
        package, obj = deepcopy(material_package), deepcopy(material_object)
        set_import_name(package, path)
        set_import_name(obj, short_name(path))
        imports.append(package)
        obj.update(OuterIndex=-len(imports), ClassName="VoyageItemPart")
        imports.append(obj)
        asset["NameMap"].extend([path, short_name(path)])
        part_indices[part] = -len(imports)
        export["CreateBeforeSerializationDependencies"].append(-len(imports))

    def entries(name, components):
        return [[dict(deepcopy(key), Name=name, Value=part_indices[part]),
                 dict(deepcopy(count), Name=name, Value=amount)]
                for part, amount in components.items()]

    recipe = deepcopy(repair)
    recipe.update(Name="Components", Value=entries("Components", BUILD_COMPONENTS))
    repair["Value"] = entries("RepairComponents", REPAIR_COMPONENTS)
    export["Data"].append(recipe)


def virtual_path(package):
    return "Voyage/Content/" + package.removeprefix("/Game/") + ".uasset"


def prepare(package, game, mapping, scratch, stage):
    local = scratch / short_name(package)
    local.mkdir(parents=True)
    extracted = pipeline("Extract-VoyagePackage.ps1", Filter=package.removeprefix("/Game/"),
                         GameRoot=game, OutputRoot=local / "source")
    require(extracted["assetCount"] == 1 and read(extracted["manifestPath"])["steamBuildId"] ==
            mapping["steamBuildId"], "Stock extraction identity mismatch")
    relative = virtual_path(package)
    stock = Path(extracted["outputPath"]) / relative
    decoded = local / "stock.json"
    patched = local / "patched.json"
    destination = stage / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    writer = TOOLS.parent / ".tools/bin/UAssetGUI.exe"

    def convert(arguments):
        pipeline("Invoke-VoyageBoundedTool.ps1", Executable=writer, Arguments=["--portable", *arguments],
                 OutputRoot=local / "writer-logs", MemoryLimitMB=2048, TimeoutSeconds=60)

    version, mappings = mapping["engineVersion"], mapping["mappingsPath"]
    convert(["tojson", stock, decoded, version, mappings])
    asset = read(decoded)
    export, = asset["Exports"]
    require(asset["FolderName"] == package and export["ObjectName"] == short_name(package)
            and asset["HasUnversionedProperties"], "Unexpected stock package format")
    fields = {field["Name"]: field for field in export["Data"]}
    if package == SKILL:
        patch_skill(asset, export, fields)
        replace_icon(asset, fields["Icon"], "/Game/UI/Icons/Generated/T_Icon_HornBuildable")
    else:
        patch_item(asset, export, fields)
        replace_icon(asset, fields["Icon"], "/Game/UI/Icons/IconMissing")
        add_placement_generator(asset, export, fields)
    patch_description(export, fields)
    write(patched, asset)
    convert(["fromjson", patched, destination, mappings, version])


def check_packed(package, container, game):
    def properties(**source):
        result = pipeline("Get-VoyageAssetJson.ps1", Query=virtual_path(package), GameRoot=game, **source)
        return read(result["jsonPath"])

    expected = properties()
    obj, = expected
    props = obj["Properties"]
    props["Icon"] = {"ObjectName": f"Texture2D'{short_name(ICON)}'", "ObjectPath": ICON + ".0"}
    props["Description"] = dict(Namespace=DESCRIPTION_NAMESPACE, Key=DESCRIPTION_KEY,
                                SourceString=DESCRIPTION, LocalizedString=DESCRIPTION)
    actual = properties(Source="Mod", ModContainer=container)
    if package == SKILL:
        props["Unlock"].update(UnlockMethod="EVoyageSkillUnlockMethod::Tier", Requirement=RESEARCH_TIER)
        props["Items"] = [{"ObjectName": f"VoyageItem'{short_name(ITEM)}'", "ObjectPath": ITEM + ".0"}]
    else:
        props["bIsDismantlable"] = True
        props["CraftTime"] = CRAFT_TIME_SECONDS
        props["DismantleDuration"] = DISMANTLE_DURATION_SECONDS
        props["DroppedActor"]["AssetPathName"] = CHAMBER + "." + short_name(CHAMBER) + "_C"
        for field, components in (("Components", BUILD_COMPONENTS), ("RepairComponents", REPAIR_COMPONENTS)):
            props[field] = [{"Key": f"VoyageItemPart'{PARTS}{part}.DA_Part_{part}'", "Value": amount}
                            for part, amount in components.items()]
        inner_name = GENERATOR_CLASS + "_0"
        require(len(actual) == 2, "Expected the item and its owned generator")
        root_index, = [i for i, record in enumerate(actual) if record["Name"] == short_name(ITEM)]
        inner_index = 1 - root_index
        props["CraftingLocationGenerator"] = {
            "ObjectName": f"{GENERATOR_CLASS}'{short_name(ITEM)}:{inner_name}'",
            "ObjectPath": f"{ITEM}.{inner_index}",
        }
        expected.insert(inner_index, {
            "Type": GENERATOR_CLASS, "Name": inner_name,
            "Flags": "RF_Public | RF_Transactional | RF_WasLoaded | RF_LoadCompleted",
            "Class": f"BlueprintGeneratedClass'{GENERATOR}.{GENERATOR_CLASS}'",
            "Outer": {"ObjectName": f"VoyageItem'{short_name(ITEM)}'", "ObjectPath": f"{ITEM}.{root_index}"},
            "Template": {"ObjectName": f"{GENERATOR_CLASS}'Default__{GENERATOR_CLASS}'",
                         "ObjectPath": GENERATOR + ".1"},
            "Properties": {"MaxRange": PLACEMENT_RANGE_CM},
        })
    require(actual == expected,
            f"Packaged export differs from the expected stock changes: {package}")


def check_render_geometry(container, game, run):
    request = run / "chamber-geometry.json"
    write(request, {
        "schemaVersion": 1,
        "source": {"kind": "utoc", "utoc": str(Path(container).resolve())},
        "assets": [{
            "id": "chamber", "package": MESH, "decodeNanite": True,
            "expectations": [
                {"fact": "/nanite/decodeStatus", "equals": "decoded"},
                {"fact": "/nanite/decodedTriangles", "min": 1},
                {"fact": "/rayTracing/proxyPresent", "equals": True},
                {"fact": "/rayTracing/proxyLodCount", "min": 1},
                {"fact": "/rayTracing/usingRenderingLods", "equals": True},
                {"fact": "/renderingLods/0/vertices", "min": 1},
            ],
        }],
    })
    result = run_windows_powershell(["-File", str(TOOLS / "Test-VoyageStaticMesh.ps1"),
                                     "-RequestPath", str(request), "-GameRoot", str(game),
                                     "-OutputDirectory", str(run / "chamber-geometry")])
    require(result == 0, f"Packed chamber render geometry failed validation: {run}")


def check_chamber(container, game):
    def objects(package):
        result = pipeline("Get-VoyageAssetJson.ps1", Query=virtual_path(package), Source="Mod",
                          ModContainer=container, GameRoot=game)
        return read(result["jsonPath"])

    mesh = objects(MESH)
    surface, = [row for row in mesh if row["Type"] == "StaticMesh"]
    nanite = surface["RenderData"]["NaniteResources"]
    require(nanite["NumRootPages"] > 0 and nanite["NumClusters"] > 0 and nanite["NumInputTriangles"] > 0,
            "Cooked chamber is missing its Nanite geometry")
    anchors = {row["Properties"]["SocketName"] for row in mesh if row["Type"] == "StaticMeshSocket"}
    require(anchors == {"PodCapture", "PodLocation", "Electricity", "FreshWater"}, "Incomplete mesh mounts")
    body, = [row["Properties"] for row in mesh if row["Type"] == "BodySetup"]
    boxes = body["AggGeom"]["BoxElems"]
    require(len(boxes) == 14 and all(box["Rotation"]["Pitch"] == box["Rotation"]["Roll"] == 0
                                    for box in boxes), "Review chamber collision")
    require(max(abs(box["Center"]["X"]) + box["X"] / 2 for box in boxes) <= 220.1,
            "Chamber collision extends beyond visible side geometry")
    side_walls = [box for box in boxes if abs(abs(box["Center"]["X"]) - 158) < 0.1]
    require(len(side_walls) == 2 and all(abs(box["Center"]["Y"] + 50) < 0.1 and
                                         abs(box["X"] - 56) < 0.1 and abs(box["Y"] - 260) < 0.1
                                         for box in side_walls), "Chamber side walls differ from fitted collision")
    bulges = [box for box in boxes if abs(abs(box["Center"]["X"]) - 201) < 0.1]
    require(len(bulges) == 2 and all(abs(box["X"] - 38) < 0.1 and abs(box["Y"] - 130) < 0.1
                                     for box in bulges), "Chamber side bulges differ from fitted collision")
    support_z = min(box["Center"]["Z"] - box["Z"] / 2 for box in boxes)
    bounds = surface["Properties"]["ExtendedBounds"]
    placement_z = bounds["Origin"]["Z"] - bounds["BoxExtent"]["Z"]
    require(abs(support_z) < 0.1 and abs(placement_z - support_z) < 0.1,
            f"Chamber placement floor {placement_z:.3f} cm differs from its feet at {support_z:.3f} cm")
    actor = objects(CHAMBER)
    parts = {row["Name"]: row.get("Properties", {}) for row in actor}
    steam = "/Game/VFX/Environment/Indoors/NS_Steam_Falling_Collision"
    for name, system in (("SteamLeft", steam), ("SteamRight", steam),
                         ("SteamRear", steam), ("TankFrost", POD_MIST)):
        component = parts[name + "_GEN_VARIABLE"]
        require(component["Asset"]["ObjectPath"].rsplit(".", 1)[0] == system and
                component["bAutoActivate"] is False, f"Unexpected particle source or startup state: {name}")
    prepare_tank, = [row for row in actor if row["Name"] == "PrepareTank" and row["Type"] == "Function"]
    layer = parts["TankFluid_GEN_VARIABLE"]
    require(FLUID in json.dumps(prepare_tank) and layer.get("TranslucencySortPriority") == 2
            and not layer.get("StaticMesh") and
            (layer["BodyInstance"].get("CollisionProfileName") == "NoCollision" or
             layer["BodyInstance"].get("CollisionEnabled") == "ECollisionEnabled::NoCollision"),
            "Unexpected material, sort order or placement geometry for TankFluid")
    require("TankRime_GEN_VARIABLE" not in parts and parts["TankFrost_GEN_VARIABLE"]["bVisible"] is False,
            "Expected only the initially hidden stock pod mist")
    lamp = parts["ChamberLight_GEN_VARIABLE"]
    color = lamp["LightColor"]
    require(lamp["bVisible"] is False and (color["R"], color["G"], color["B"]) == (133, 198, 255)
            and lamp["SoftSourceRadius"] == 1000 and lamp["bCastVolumetricShadow"],
            "Unexpected chamber spotlight color, scattering or initial visibility")
    activity = parts["SupportActivity_GEN_VARIABLE"]
    require(activity["Asset"]["ObjectPath"].rsplit(".", 1)[0] == "/Game/ModulesAnimations/LazarusRack/PS_LazarusRack"
            and not activity["bAutoActivate"], "Unexpected active rack effect")
    power_lighting, = [row["ScriptBytecode"] for row in actor if row["Name"] == "SetChamberPower"]
    require("ChamberRing" not in json.dumps(power_lighting), "Idle rack enables the active rings")
    lighting, = [row["ScriptBytecode"] for row in actor if row["Name"] == "SetSupportActivity"]
    statements = [json.dumps(step) for step in lighting]
    for index in (1, 3, 4, 5):
        ring = parts[f"ChamberRing{index}_GEN_VARIABLE"]
        expected = ("/Game/AssetSets/Modules/Lazarus_Rack/Materials/M_Emissive_RingLights_Inst" if index == 1
                    else "/Game/AssetSets/Launch_site/Materials/MI_Lazarus_Rack_Emissive")
        mesh_path = ("/Game/VFX/Shared/StaticMesh/Round/SM_VFX_SHAR_Ring_Twisted_2M_1sided" if index == 4
                     else "/Game/Automation/Maps/_GENERATED/danie/Cylinder_068F1BAB")
        calls = [step for step in statements if f'"Name": "ChamberRing{index}"' in step]
        require(any(expected in call and "SetMaterial" in call for call in calls)
                and any(mesh_path in call and "SetStaticMesh" in call for call in calls)
                and not ring.get("StaticMesh") and ring["bVisible"] is False,
                f"Unexpected emissive ring material or placement mesh: {index}")
    module, = [row["Properties"] for row in actor
               if row["Type"] == "VoyageCustomModuleComponent" and row["Name"] == "ModuleComponent"]
    require(module.get("ItemAsset", {}).get("ObjectPath", "").rsplit(".", 1)[0] == ITEM,
            "Chamber module must identify its dismantlable rack item")
    costs = {row["Key"].split("::")[-1]: row["Value"] for row in module.get("ConsumptionsOn", [])}
    standby = {row["Key"].split("::")[-1]: row["Value"] for row in module.get("ConsumptionsStandby", [])}
    capacity = module.get("MaxResources", [])
    require(costs == {"Electricity": 2500} and standby == costs
            and module.get("AutomaticMaxResourceBuffer", 0) == 0.5 and not capacity
            and not module["ConfigData"].get("bAutoStartModule")
            and module["ConfigData"]["bAcceptResourceOfferOff"]
            and module["ConfigData"]["bAcceptResourceOfferProduction"],
            "Rack requires constant native 2500 W demand and native automatic resource buffers")
    processes = module.get("Processes", [])
    require(len(processes) == 1 and processes[0]["ID"] == "PodSupport", "Missing native pod-support process")
    process = processes[0]
    recipes = process["Recipes"]
    inputs = {row["Key"].split("::")[-1]: row["Value"] for row in recipes[0]["Inputs"]} if len(recipes) == 1 else {}
    require(inputs == {"FreshWater": 100}
            and process["bRequired"] is False and process["bRequiresPower"] is True
            and process["bApplyModifiers"] is False and process["Speed"] == 1
            and process["RunIn"].split("::")[-1] == "On",
            "Pod support must be optional, power-gated and consume only 100 water per hour")
    supply, = [row["ScriptBytecode"] for row in actor if row["Name"] == "RefreshSupply"]
    require("GetProcessState" in json.dumps(supply) and "RemoveResource" not in json.dumps(supply),
            "Supply status must read native process outcomes without withdrawing resources")
    sockets = {row["Name"]: row["Properties"] for row in actor if row["Type"] == "VoyageModuleSocketViewComponent"}
    require(set(sockets) == {"Electricity_GEN_VARIABLE", "FreshWater_GEN_VARIABLE"}, "Unexpected rear ports")
    water_limits = sockets["FreshWater_GEN_VARIABLE"]["Port"]["Bandwidth"]
    require(water_limits["Input"] == 0 and water_limits["Output"] == 0, "Empty rack water inlet must be closed")
    for name, asset in (("Electricity", "DA_Socket_ElectricData"), ("FreshWater", "DA_Socket_LiquidData_Water")):
        require(sockets[name + "_GEN_VARIABLE"]["DataAsset"]["AssetPathName"].endswith("." + asset),
                f"Unexpected {name} socket asset")
    catch, = [row["Properties"] for row in actor if row["Type"] == "VoyagePhysicalSnapSocketComponent"]
    require(catch["SocketTypeOverride"] == "Lazarus" and
            catch["DataAsset"]["AssetPathName"].endswith(".DA_GenericPhysicsSnapSocket_Female"), "Unexpected lower catch")


def build(args):
    game = args.game_root.resolve()
    mapping = pipeline("Get-VoyageMappings.ps1", GameRoot=game)
    pipeline("Assert-VoyageModGameBuild.ps1", ModRoot=MOD, ActualSteamBuildId=mapping["steamBuildId"],
             IgnorePinnedGameVersion=args.ignore_pinned_game_version)
    run = Path(pipeline("New-VoyageModRun", ModRoot=MOD))
    print(f"Candidate run: {run}", flush=True)
    scratch = run / "scratch"
    project = pipeline("New-VoyageModProjectCopy", ModRoot=MOD, Destination=scratch / "Project")
    cooked = pipeline("Invoke-VoyageModCookAssets", ModRoot=MOD, ProjectFile=project,
                      EngineRoot=args.engine_root.resolve(), OutputRoot=scratch, Packages=COOKED_PACKAGES,
                      TaggedPackages=[CHAMBER])
    stage = Path(cooked["stage"])
    packages = PATCHED_PACKAGES + COOKED_PACKAGES
    for package in PATCHED_PACKAGES:
        prepare(package, game, mapping, scratch, stage)
    packed = pipeline("New-VoyageModContainer", ModRoot=MOD, Stage=stage, OutputRoot=run / "container",
                      Packages=packages, ParserVersion="UE5_8", GameRoot=game, ContainerName=MOD.name + "_P")
    for package in PATCHED_PACKAGES:
        check_packed(package, packed["container"], game)
    check_chamber(packed["container"], game)
    check_render_geometry(packed["container"], game, run)
    icon_json = pipeline("Get-VoyageAssetJson.ps1", Query=virtual_path(ICON), Source="Mod",
                         ModContainer=packed["container"], GameRoot=game)
    texture, = read(icon_json["jsonPath"])
    require((texture["Type"], texture["Name"]) == ("Texture2D", short_name(ICON)),
            "Packed rack icon is missing or has the wrong type")
    version = "V" + str(int((MOD / "version.txt").read_text().strip()) + 1)
    archive = run / f"{MOD.name}-{version}.zip"
    pipeline("New-VoyageVortexArchive.ps1", Container=packed["container"], Archive=archive)
    manifest = pipeline("New-VoyageReleaseManifest.ps1", ReleaseRoot=run, Mod=MOD.name, Version=version,
                        Container=packed["container"], Archive=archive, SourcePath=MOD, GameRoot=game,
                        AllowDirtySource=args.allow_dirty_source)
    report = dict(steamBuildId=mapping["steamBuildId"], mappings=mapping["mappingsPath"],
                  verifiedPackages=packages, archive=str(archive), manifest=manifest["manifestPath"],
                  gameplay="pending")
    write(run / "build-report.json", report)
    pipeline("Remove-VoyageModScratch", ModRoot=MOD, RunRoot=run, Path=scratch)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game-root", type=Path, default=Path("P:/SteamLibrary/steamapps/common/Voyage"))
    parser.add_argument("--engine-root", type=Path, default=Path("P:/UnrealEngine/UE_5.8"))
    parser.add_argument("--allow-dirty-source", action="store_true")
    parser.add_argument("--ignore-pinned-game-version", action="store_true")
    args = parser.parse_args()
    with engine_slot("Build BuildableLazarusRack"):
        build(args)
