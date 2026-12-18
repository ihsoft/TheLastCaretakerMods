"""Repository commands backed by the Voyage Tools API."""
import argparse
from pathlib import Path

from . import asset_query, executable
from . import (Game, InstallOptions, ValidatedRelease, cli, create_mod,
               installation_status, validate_settings)


def main():
    parser = argparse.ArgumentParser(prog="python -m tools.voyage_tools", description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    asset_query.arguments(actions)
    executable.arguments(actions)
    new = actions.add_parser("new-mod", help="Create a documentation-only mod skeleton")
    new.add_argument("name")
    new.add_argument("--summary", required=True)
    settings = actions.add_parser("validate-settings", help="Check a flat schema and distributed INI")
    settings.add_argument("--schema", type=Path, required=True)
    settings.add_argument("--ini", type=Path, required=True)
    status = actions.add_parser("status", help="Inspect installed packages without writing to the game")
    status.add_argument("--game-root", type=Path)
    status.add_argument("--summary", action="store_true")
    compare = status.add_mutually_exclusive_group()
    compare.add_argument("--install-manifest", type=Path, help="Completed legacy installation record")
    compare.add_argument("--release-manifest", type=Path, help="Voyage Tools candidate and its ZIP")
    status.add_argument("--allow-dirty-source", action="store_true")
    args = parser.parse_args()
    if hasattr(args, "operation"):
        result = args.operation(Game.open(), args)
    elif args.action == "new-mod":
        result = create_mod(args.name, args.summary)
    elif args.action == "validate-settings":
        result = validate_settings(args.schema.resolve(), args.ini.resolve())
    elif args.release_manifest:
        options = InstallOptions(args.release_manifest, args.game_root, args.allow_dirty_source)
        result = ValidatedRelease.from_manifest(options).installation_status(summary=args.summary)
    else:
        if args.allow_dirty_source:
            parser.error("--allow-dirty-source requires --release-manifest")
        result = installation_status(Game.open(game_root=args.game_root), install_manifest=args.install_manifest,
                                     summary=args.summary)
    cli.print_result(result)
    if args.action == "inspect" and result.get("status") in ("partial", "failed"):
        raise SystemExit(1)


if __name__ == "__main__":
    with cli.report_errors():
        main()
