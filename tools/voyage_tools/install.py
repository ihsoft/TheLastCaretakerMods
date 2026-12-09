"""Install a candidate using its validated release layout."""

from . import ValidatedRelease, cli
from .archive import Layout


def main():
    options, validate_only = cli.parse_install_args()
    layout = Layout.from_manifest(options.release_manifest)
    release = ValidatedRelease(layout, options)
    cli.print_result(release.summary() if validate_only else release.install())


if __name__ == "__main__":
    with cli.report_errors():
        main()
