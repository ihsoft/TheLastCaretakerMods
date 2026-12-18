"""Install a candidate using its validated release layout."""

from . import ValidatedRelease, cli


def main():
    options, validate_only = cli.parse_install_args()
    release = ValidatedRelease.from_manifest(options)
    cli.print_result(release.summary() if validate_only else release.install())


if __name__ == "__main__":
    with cli.report_errors():
        main()
