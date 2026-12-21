"""Inspect compressed Voyage world slots (.sav) read-only."""
import argparse
import json
from pathlib import Path

from . import load_decoder, unpack_save, write_gvas, search_actors, inspect, compare


def actor_id(text):
    try:
        value = int(text, 16 if text.lower().startswith("0x") else 10)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a decimal or 0x-prefixed ID") from None
    if not 0 <= value < 2**64:
        raise argparse.ArgumentTypeError("expected an unsigned 64-bit ID")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine-root", type=Path, help="Override engine_root in voyage.local.toml")
    commands = parser.add_subparsers(dest="command", required=True)
    unpack = commands.add_parser("unpack", help="write the uncompressed GVAS to a new file")
    unpack.add_argument("save", type=Path, help="compressed world slot (.sav)")
    unpack.add_argument("output", type=Path, help="new GVAS path, e.g. Tmp/voyage-save/before.gvas")
    find = commands.add_parser("find", help="find persistent IDs by item, class or cell",
                               description="Combine filters to narrow the search. At least one is required.")
    find.add_argument("save", type=Path, help="compressed world slot (.sav)")
    find.add_argument("--item", help="case-insensitive asset name substring")
    find.add_argument("--class", dest="actor_class",
                      help="case-insensitive actor class path substring")
    find.add_argument("--cell", help="exact saved cell, e.g. 80:5 or --cell=-2:5")
    find.add_argument("--limit", type=int, default=20, help="maximum matches shown (default 20)")
    actor = commands.add_parser("actor", help="look up a persistent ID and its replacement links")
    actor.add_argument("save", type=Path, help="compressed world slot (.sav)")
    actor.add_argument("id", type=actor_id, help="decimal or 0x-prefixed uint64 from find or a link")
    actor.add_argument("--compare", type=Path, metavar="LATER_SAVE",
                       help="show changed records and links in a later .sav from the same world")
    args = parser.parse_args()
    if args.command == "find":
        if not (args.item or args.actor_class or args.cell):
            find.error("supply --item, --class or --cell")
        if args.limit < 1:
            find.error("--limit must be positive")
    source = args.save
    try:
        decode = load_decoder(args.engine_root)
        if args.command == "unpack":
            payload = unpack_save(source, decode)
            write_gvas(args.output, payload)
            result = dict(output=str(args.output.resolve()), bytes=len(payload))
        elif args.command == "find":
            result = search_actors(unpack_save(source, decode), item=args.item,
                                   actor_class=args.actor_class, cell=args.cell, limit=args.limit)
        else:
            before = inspect(unpack_save(source, decode), args.id)
            result = dict(id=hex(args.id), save=str(source), worlds=before)
            if args.compare:
                source = args.compare
                after = inspect(unpack_save(source, decode), args.id)
                result.update(compare=str(source), changes=compare(before, after))
        print(json.dumps(result, indent=2))
    except (OSError, ValueError, AttributeError) as error:
        parser.exit(1, f"{args.command}: {source}: {error}\n")


if __name__ == "__main__":
    main()
