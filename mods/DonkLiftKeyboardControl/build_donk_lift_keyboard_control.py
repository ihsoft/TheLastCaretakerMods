from pathlib import Path

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import PatchMod, cli

PROJECT = Path(__file__).parent / "Project/Voyage.uproject"


def main():
    mod = PatchMod(PROJECT)
    # World cells reference the forklift's component templates by their original paths.
    mod.inherit("/Game/Blueprints/Vehicles/BP_Forklift_Possesable",
                parent="/Game/Mods/DonkLiftKeyboard/BP_Forklift_Original",
                preserve_instances=True)
    # JetSki shares the stock keyboard layout. Only the forklift gets our X/C actions.
    controls = mod.import_data_asset("/Game/Game/Input/Vehicle/DA_Input_Context_Forklift")
    controls.redirect_map_entry("InputMappingContext", "EInputDeviceType::MouseKeyboard",
                                source="/Game/Game/Input/Vehicle/IMC_Forklift_Keyboard",
                                destination="/Game/Mods/DonkLiftKeyboardControl/IMC_Forklift_Keyboard")
    cli.print_result(mod.build().summary())


if __name__ == "__main__":
    with cli.no_arguments():
        main()
