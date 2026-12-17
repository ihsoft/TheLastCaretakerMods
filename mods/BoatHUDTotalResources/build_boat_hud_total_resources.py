from pathlib import Path

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import PatchMod, cli

PROJECT = Path(__file__).parent / "Project/Voyage.uproject"


def main():
    mod = PatchMod(PROJECT)
    # The game loads our child at the stock path. Its parent supplies the original HUD.
    mod.inherit("/Game/UI/Game/HUD/BP_VoyageIngameBoatHud",
                parent="/Game/Mods/Boat/BP_VoyageIngameBoatHud_O")
    cli.print_result(mod.build().summary())


if __name__ == "__main__":
    with cli.no_arguments():
        main()
