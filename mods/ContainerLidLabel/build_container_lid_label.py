from pathlib import Path

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import LogicMod, cli

PROJECT = Path(__file__).parent / "Project/Voyage.uproject"


def main():
    mod = LogicMod(PROJECT,
                   ini="Assets/ContainerLidLabel.ini",
                   ini_schema="ContainerLidLabel.settings.json")
    # In the Unreal project, ModActor adds names and icons to container lids
    # and applies the capacity limits from the mod's INI.
    candidate = mod.build()
    cli.print_result(candidate.summary())


if __name__ == "__main__":
    with cli.no_arguments():
        main()
