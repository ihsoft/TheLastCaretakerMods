if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import StockMod, cli


def main():
    mod = StockMod("ScopeFix")
    mod.override("/Game/Data/Assets/Weapon/DA_Weapon_ElectricRifle").replace(
        "ADSCameraOffset", expect=(-2, 0, 13.5), value=(-2.74, 0, 13.5))
    mod.override("/Game/Data/Assets/Attachments/DA_Weapon_Attachment_Sight_RedDot").replace(
        "ADSCameraOffset", expect=(1, 0, 0.275), value=(1.13, 0, 0.275))

    candidate = mod.build()
    cli.print_result(candidate.summary())


if __name__ == "__main__":
    with cli.no_arguments():
        main()
