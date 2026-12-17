"""Build the loader-free Gyro patch from the maintained Unreal project."""
from pathlib import Path

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from mods.StableGyro.mooring_plate import make_mooring_plate
from tools.voyage_tools import PatchMod, cli

PROJECT = Path(__file__).parent / "Project/Voyage.uproject"
ITEM = "/Game/Data/Assets/Modules/DA_Item_Module_GyroCopter"
PLATE = "/Game/Mods/StableGyro/StableGyroMooringPlatePositiveY/StaticMeshes/StableGyroMooringPlatePositiveY"


def gyro_mod():
    mod = PatchMod(PROJECT,
                   ini="Assets/StableGyro.ini", ini_schema="StableGyro.settings.json")
    item = mod.import_data_asset(ITEM)
    item.precondition("DroppedActor",
                      "/Game/Blueprints/Vehicles/BP_GyroCopter_Possessable.BP_GyroCopter_Possessable_C")
    item.replace("DroppedActor", "/Game/Mods/StableGyroCtrl/BP_GyroCopter_StablePilot.BP_GyroCopter_StablePilot_C")
    mod.derive_static_mesh(PLATE, recipe=make_mooring_plate)
    mod.require_static_mesh(PLATE, min_nanite_triangles=1)
    return mod


def build():
    return gyro_mod().build()


if __name__ == "__main__":
    with cli.no_arguments():
        cli.print_result(build().summary())
