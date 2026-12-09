if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import PatchMod, cli


def main():
    mod = PatchMod.from_stock("ScopeFix")
    rifle = mod.override("/Game/Data/Assets/Weapon/DA_Weapon_ElectricRifle")
    rifle.precondition("ADSCameraOffset", "==", (-2, 0, 13.5))
    rifle.replace("ADSCameraOffset", (-2.74, 0, 13.5))

    sight = mod.override("/Game/Data/Assets/Attachments/DA_Weapon_Attachment_Sight_RedDot")
    sight.precondition("ADSCameraOffset", "==", (1, 0, 0.275))
    sight.replace("ADSCameraOffset", (1.13, 0, 0.275))

    candidate = mod.build()
    cli.print_result(candidate.summary())


if __name__ == "__main__":
    with cli.no_arguments():
        main()
