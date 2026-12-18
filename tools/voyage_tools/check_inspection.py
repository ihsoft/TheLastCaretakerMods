"""Verify the published reader on a small, build-specific stock sample."""

from .game import Game


REVIEWED_BUILDS = ("27024100", "27464364")


def check(game):
    if game.steam_build_id not in REVIEWED_BUILDS:
        raise ValueError(f"Review inspection controls for Steam build {game.steam_build_id}, reviewed {REVIEWED_BUILDS}")

    with game.open_assets() as reader:
        cable = "/Game/Blueprints/Cables/BP_ModuleCable_Mooring"
        result = reader.inspect("Voyage/Content/Blueprints/Cables/BP_ModuleCable_Mooring.uasset")
        if (result.status != "ok" or result.name != cable or
                list(result.exports.values()) != reader.load(cable).objects):
            raise ValueError(f"Blueprint readback differs for {cable}: {result.issues}")

        result = reader.inspect("Voyage/Plugins/Channel37/Content/Audio/FootSteps/E_FootStepState.uasset")
        if (result.name != "/Channel37/Audio/FootSteps/E_FootStepState" or result.status != "ok"
                or result.exports[0].get("Type") != "UserDefinedEnum"):
            raise ValueError(f"Plugin mount or enum readback changed: {result.name}, {result.issues}")

        # The cook kept a field name but stripped its owner. Losing the path
        # during JSON serialization used to hide both reads and assignments.
        result = reader.inspect("Engine/Plugins/Experimental/Landmass/Content/Landscape/"
                                "BlueprintBrushes/Libraries/Landmass_FunctionLibrary.uasset")
        if result.status != "ok":
            raise ValueError(f"Review Landmass function library: {result.issues}")
        script = result.exports[3]["ScriptBytecode"]
        for expr in (script[0]["Expression"]["Parameters"][0], script[9]["Variable"]):
            field = expr["ContextExpression"]["Variable"]
            if not field or field.get("Path") != ["CopyRT_MID"] or field.get("ResolvedOwner") is not None:
                raise ValueError(f"Review ownerless Kismet field path: {field}")

        maps = "Voyage/Content/Maps/VoyageWorld2/_Generated_/"
        result = reader.inspect(maps + "00FNNYFTVKYLZP1PB4REGKABO.umap")
        if (result.status != "ok" or result.declared_exports != 15 or
                len(result.exports[3].get("MaterialAssetHardRefs", [])) != 2):
            raise ValueError(f"Review FastGeo collision data and material references: {result.issues}")

        result = reader.inspect(maps + "001T59XGJE3XW55SVM8EE6YJO.umap")
        if result.status != "ok":
            raise ValueError(f"FastGeo HLOD is unreadable: {result.issues}")
        cluster = result.exports[0]["HLODs"][0]
        component = cluster["InstancedStaticMeshComponents"][0]
        cell = component["SpatialHashes"][0]
        if (cluster["HLODGuidType"] != 0 or len(component["PerInstanceSMData"]) != 1
                or cell["NumInstances"] != 1 or cell["Location"]["Level"] != 14
                or cell["Location"]["Coord"] != {"X": 32, "Y": 16, "Z": -1}):
            raise ValueError("Review FastGeo transforms and spatial bounds")

        result = reader.inspect(maps + "BAJZO0VBN346EJ7EIHNKDZCOP.umap")
        if result.status != "ok":
            raise ValueError(f"FastGeo light is unreadable: {result.issues}")
        light = result.exports[0]["ComponentClusters"][0]["PointLightComponents"][0]["SceneProxy"]
        if light["ComponentName"] != "LightComponent0" or light["LevelName"] != result.name:
            raise ValueError("Review FastGeo light component identity")

        result = reader.inspect("Voyage/Content/Megaplant_Library/Shrub_Beach_Rose/"
                                "Shrub_Beach_Rose_01/PVE_Beach_Rose_01_Data.uasset")
        if result.status != "ok" or len(result.exports[0]["Properties"]["PresetVariations"]) != 4:
            raise ValueError(f"Review procedural vegetation preset: {result.issues}")

        if reader.acl:
            result = reader.inspect("Voyage/Content/Characters/Aquatic_01_C/AS_LaserShark_LaserOpen.uasset")
            if result.status != "ok" or not result.exports[0]["CompressedCurveData"][
                    "FloatCurves"][0]["FloatCurve"]["Keys"]:
                raise ValueError(f"ACL animation curves are unreadable: {result.issues}")

        # Retain a genuine gap to distinguish successful decoding from swallowed errors.
        path = maps + "001HALOPJH0G9DF532IPXJOX8.umap"
        result = reader.inspect(path)
        if (result.declared_exports != 35 or set(result.exports) != set(range(35)) - {31, 32}
                or [issue.ordinal for issue in result.issues] != [31, 32]
                or any("VoyageScatterPointTile" not in issue.detail for issue in result.issues)):
            raise ValueError(f"Review strict reading of {path} (possible parser fix or hidden error). "
                             f"Exports {sorted(result.exports)}, issues {result.issues}")

        return f"Inspection controls passed for Steam {game.steam_build_id}, CUE4Parse {reader.cue_commit}"


if __name__ == "__main__":
    print(check(Game.open()))
