"""Package the standalone Hello World catalogue for More Macros."""
from pathlib import Path

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import UPluginMod, cli

PROJECT = Path(__file__).parent / "Project/Voyage.uproject"


def main():
    example = UPluginMod(PROJECT)
    cli.print_result(example.build().summary())


if __name__ == "__main__":
    with cli.no_arguments():
        main()
