"""Prepare the local Voyage tools without starting a mod build."""

import argparse
from pathlib import Path

from . import cli
from .toolchain import prepare_tools


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "The viewer only needs Python with pip. Native builds can also require Git, Cargo and the .NET 10 SDK. "
        "Uses PATH and optional cargo_home and rustup_home in voyage.local.toml."))
    parser.add_argument("tools", nargs="*", metavar="TOOL", type=str.lower,
                        help="cue4parse (default), retoc (Rust library), retoc-cli (fork checks), viewer, "
                             "or python alone for all Python dependencies")
    parser.add_argument("--rebuild", action="store_true", help="Rebuild even if already installed")
    parser.add_argument("--acl", action="store_true", help="Include the Windows ACL animation decoder in CUE4Parse")
    parser.add_argument("--sources", type=Path, help="Build from clean local forks under this directory")
    parser.add_argument("--output", type=Path, help="Build a private selection in a fresh directory under Tmp")
    args = parser.parse_args()
    with cli.report_errors():
        cli.print_result(prepare_tools(*args.tools, rebuild=args.rebuild, acl=args.acl,
                                       sources=args.sources, output=args.output))


if __name__ == "__main__":
    main()
