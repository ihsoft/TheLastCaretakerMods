if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import cli
from mods.ContainerLidLabel.definition import mod


def main():
    report = mod.settings.validate()
    cli.print_result(report)


if __name__ == "__main__":
    with cli.no_arguments():
        main()
