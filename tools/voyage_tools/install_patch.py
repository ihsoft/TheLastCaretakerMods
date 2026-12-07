"""Install a plain <Mod>_P container from a schema 4 release."""

if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import ValidatedRelease, cli
from tools.voyage_tools.archive import Layout


def main():
    name, options, validate_only = cli.parse_patch_args()
    release = ValidatedRelease(Layout(name), options)
    if validate_only:
        cli.print_result(release.summary())
        return

    result = release.install()
    cli.print_result(result)


if __name__ == "__main__":
    with cli.report_errors():
        main()
