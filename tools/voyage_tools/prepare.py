"""Prepare the local Voyage tools without starting a mod build."""

import argparse

from . import cli
from .toolchain import prepare_tools


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Requires Python with pip, Git, Cargo and the .NET 10 SDK for a first build. "
        "Uses PATH and optional cargo_home and rustup_home in voyage.local.toml."))
    parser.add_argument("tools", nargs="*", metavar="TOOL", type=str.lower,
                        help="retoc, cue4parse or uassetapi (default: retoc and cue4parse)")
    parser.add_argument("--rebuild", action="store_true", help="Rebuild even if already installed")
    parser.add_argument("--acl", action="store_true", help="Include the Windows ACL animation decoder in CUE4Parse")
    args = parser.parse_args()
    with cli.report_errors():
        cli.print_result(prepare_tools(*args.tools, rebuild=args.rebuild, acl=args.acl))


if __name__ == "__main__":
    main()
