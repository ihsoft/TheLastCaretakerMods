if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import cli
from mods.ContainerLidLabel.definition import mod


def main():
    # In the Unreal project, ModActor adds names and icons to container lids
    # and applies the INI capacity limits. definition.py lists the Blueprints and INI schema.
    candidate = mod.build()
    cli.print_result(candidate.summary())


if __name__ == "__main__":
    with cli.no_arguments():
        main()
