from pathlib import Path

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import LogicMod, cli

PROJECT = Path(__file__).parent / "Project/Voyage.uproject"


def main():
    mod = LogicMod(PROJECT,
                   ini="Assets/ElectrifiedBuildings.ini",
                   ini_schema="ElectrifiedBuildings.settings.json")
    variants = mod.build_variants("Standard", {"Expanded": "Assets/Expanded/ElectrifiedBuildings.ini"})
    cli.print_result({name: candidate.summary() for name, candidate in variants.items()})


if __name__ == "__main__":
    with cli.no_arguments():
        main()
