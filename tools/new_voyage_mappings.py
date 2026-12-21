"""Generate Voyage mappings offline or inspect an existing mapping without starting the game."""

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.voyage_tools.assets import REQUIRED_NAMES, validate_mapping
from tools.voyage_tools.game import Game
from tools.voyage_tools.mapping_capture import capture, fingerprint, resolve
from tools.voyage_tools.native import read, write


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
    parser = argparse.ArgumentParser(description=__doc__)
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
    parser.add_argument("--output-root", type=Path, default=ROOT / "Tmp/mappings")
    args = parser.parse_args()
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
