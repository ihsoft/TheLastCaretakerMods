if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import cli
from mods.ContainerLidLabel.definition import mod


def main():
    args = cli.parse_copy_args(mod)
    project = mod.copy_project(args.destination)
    cli.print_result(project)


if __name__ == "__main__":
    with cli.report_errors():
        main()
