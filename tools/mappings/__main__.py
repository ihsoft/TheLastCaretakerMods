"""Generate Voyage mappings offline or inspect an existing mapping without starting the game."""

import argparse
import json
import struct
import sys
from pathlib import Path

from tools.voyage_tools.assets import REQUIRED_NAMES, validate_mapping
from tools.voyage_tools.game import Game
from tools.voyage_tools.native import read, write
from tools.voyage_tools.paths import REPO
from . import capture, fingerprint, resolve, register, installed_version


def run(args):
    if args.validate:
        path = args.validate
        manifest = args.manifest or path.with_name("mapping-manifest.json")
        return validate_mapping(path, read(manifest), args.expected_build,
                                args.required_name or REQUIRED_NAMES)
    game = Game.open(game_root=args.game_root)
    if args.fingerprint:
        result = fingerprint(game)
        if args.output_path:
            args.output_path.parent.mkdir(parents=True, exist_ok=True)
            write(args.output_path, result)
        return result
    if args.resolve:
        return resolve(game)
    return capture(game, args.output_root, primary_only=args.primary_assets_only,
                   native_only=args.native_defaults_only, key_folder=args.key_folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__, epilog=(
        "Run register --help to accept a reviewed candidate or version --help to read the game version."))
    commands = parser.add_subparsers(dest="command")
    version = commands.add_parser("version", help="Read the installed game version")
    version.add_argument("--game-root", type=Path)
    accept = commands.add_parser("register", help="Register a reviewed candidate")
    accept.add_argument("--candidate-directory", required=True, type=Path)
    accept.add_argument("--replace-existing", action="store_true",
                        help="Replace a reviewed full entry for the same build, engine and game version.")
    accept.add_argument("--game-version", help="Explicit version confirmed for this candidate's build.")
    accept.add_argument("--game-version-basis", help="Source for the explicit version.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--resolve", action="store_true")
    mode.add_argument("--fingerprint", action="store_true")
    mode.add_argument("--validate", type=Path, metavar="USMAP")
    mode.add_argument("--primary-assets-only", action="store_true")
    mode.add_argument("--native-defaults-only", action="store_true",
                      help="Refresh constructor defaults for an existing reviewed USMAP")
    parser.add_argument("--game-root", type=Path)
    parser.add_argument("--key-folder", metavar="NAME",
                        help="Local PAK key folder for stock Game.ini (default: Latest)")
    parser.add_argument("--output-path", type=Path, help="Write the fingerprint to this file")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--expected-build")
    parser.add_argument("--required-name", action="append")
    parser.add_argument("--output-root", type=Path, default=REPO / "Tmp/mappings")
    args = parser.parse_args()
    if args.command:
        if sys.argv[1] != args.command:
            parser.error("Place the operation before its arguments")
        if args.command == "version":
            try:
                print(json.dumps(installed_version(args.game_root)))
            except (OSError, ValueError, KeyError, ImportError, struct.error) as error:
                parser.exit(1, f"Game version extraction failed: {error}\n")
            return
        try:
            print(register(args.candidate_directory, args.game_version, args.game_version_basis,
                           replace_existing=args.replace_existing))
        except (OSError, ValueError, KeyError, TypeError, ImportError, RuntimeError,
                struct.error) as error:
            parser.exit(1, f"Mapping registration failed: {error}\n")
        return
    if not args.validate and (args.manifest or args.expected_build or args.required_name):
        parser.error("Mapping validation options require --validate")
    if args.output_path and not args.fingerprint:
        parser.error("--output-path requires --fingerprint")
    if args.key_folder is None:
        args.key_folder = "Latest"
    elif args.validate or args.resolve or args.fingerprint or args.native_defaults_only:
        parser.error("--key-folder applies only to full capture or --primary-assets-only")
    try:
        print(json.dumps(run(args)))
    except (OSError, ValueError, RuntimeError, KeyError, TypeError) as error:
        parser.exit(1, f"Voyage mappings failed: {error}\n")


if __name__ == "__main__":
    main()
