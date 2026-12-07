if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import cli
from mods.ContainerLidLabel.definition import mod


def main():
    args = cli.parse_test_args(mod)
    report = mod.run_editor_tests(**vars(args))
    cli.print_result(report)


if __name__ == "__main__":
    with cli.report_errors():
        main()
