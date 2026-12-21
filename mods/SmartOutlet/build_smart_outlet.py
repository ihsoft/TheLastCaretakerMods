from pathlib import Path

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import LogicMod, cli

PROJECT = Path(__file__).parent / "Project/Voyage.uproject"


def main():
    mod = LogicMod(PROJECT, ini="Assets/SmartOutlet.ini",
                   ini_schema="SmartOutlet.settings.json")
    # The project owns port control, interaction and sectioned INI parsing.
    cli.print_result(mod.build().summary())


if __name__ == "__main__":
    with cli.no_arguments():
        main()
