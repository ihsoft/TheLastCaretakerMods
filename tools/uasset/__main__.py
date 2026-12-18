"""Maintain the optional UAssetAPI and UAssetGUI forks and diagnose serialization."""

import argparse
from pathlib import Path

from tools.voyage_tools.cli import print_result, report_errors
from tools.voyage_tools.native import BIN
from .diagnostics import install_mapping, roundtrip
from .prepare import prepare, source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("prepare", help="Build or reuse the pinned publications")
    build.add_argument("selection", choices=("api", "gui", "both"), nargs="?", default="api")
    build.add_argument("--rebuild", action="store_true")
    build.add_argument("--output", type=Path, default=BIN, help="Candidate directory under Tmp (default: .tools/bin)")
    export = commands.add_parser("source", help="Export the pinned API sources into a fresh directory under Tmp")
    export.add_argument("output", type=Path)
    for command in (build, export):
        command.add_argument("--sources", type=Path, help="Use local fork checkouts below this root instead of fetching")
    install = commands.add_parser("install-mapping", help="Install a validated USMAP into the Windows GUI profile")
    install.add_argument("mapping", type=Path)
    test = commands.add_parser("roundtrip", help="Test the Windows GUI's portable JSON conversion")
    test.add_argument("asset", type=Path)
    test.add_argument("mapping", type=Path)
    test.add_argument("--gui", type=Path, default=BIN / "UAssetGUI.exe")
    test.add_argument("--engine", choices=("5.7", "5.8"), default="5.8")
    test.add_argument("--can-place", action="store_true")
    options = vars(parser.parse_args())
    command = options.pop("command")
    operation = {"prepare": prepare, "source": source, "install-mapping": install_mapping, "roundtrip": roundtrip}
    with report_errors():
        print_result(operation[command](**options))


if __name__ == "__main__":
    main()
