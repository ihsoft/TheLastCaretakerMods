"""Build the macro input patch and the catalogue used by the macro editor."""

from pathlib import Path

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import ContentPlugin, PatchMod, cli

PROJECT = Path(__file__).parent / "Project/Voyage.uproject"


def main():
    mod = PatchMod(PROJECT,
                   plugin=ContentPlugin("MoreMacrosCatalogue"))
    cli.print_result(mod.build().summary())


if __name__ == "__main__":
    with cli.no_arguments():
        main()
