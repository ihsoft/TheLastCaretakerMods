"""CLI for reading PAK files. The separate pak command creates archives."""

from pathlib import Path

from .cli import inspection_output
from .native import write


def arguments(actions):
    parser = actions.add_parser("paks", help="Read stock PAKs or one explicit .pak")
    commands = parser.add_subparsers(dest="command", required=True)
    find = commands.add_parser("find", help="Search index paths or list all entries")
    find.add_argument("text", nargs="?", default="", help="Case-insensitive path fragment")
    find.add_argument("--limit", type=int, default=25)
    find.add_argument("--save", action="store_true", help="Save the full selection under Tmp")
    read = commands.add_parser("read", help="Read a text entry by full index path")
    extract = commands.add_parser("extract", help="Extract one entry to a new file")
    for command in (read, extract):
        command.add_argument("path", help="Exact path from paks find")
    extract.add_argument("--output", type=Path, required=True)
    for command in (find, read, extract):
        command.add_argument("--container", type=Path, help="Only this .pak")
        command.add_argument("--key-folder", default="Latest", help="One local folder name for stock PAKs")
        command.set_defaults(operation=run)


def _entry(entry):
    return dict(container=str(entry.container), path=entry.path, size=entry.size)


def run(game, args):
    if args.command == "find" and args.limit < 1:
        raise ValueError("Expected a positive limit")
    with game.open_paks(args.container, key_folder=args.key_folder) as reader:
        if args.command == "read":
            return reader.read_text(args.path)
        if args.command == "extract":
            entry = reader.stat(args.path)
            output = reader.extract(args.path, args.output)
            return dict(**_entry(entry), output=str(output))
        matches = reader.find(args.text)
        result = dict(steamBuildId=game.steam_build_id, containers=list(map(str, reader.containers)),
                      count=len(matches), entries=[_entry(e) for e in matches[:args.limit]])
        if args.save:
            folder = inspection_output("paks")
            folder.mkdir(parents=True)
            path = folder / "inventory.json"
            write(path, dict(result, entries=[_entry(e) for e in matches]))
            result["inventoryPath"] = str(path)
        return result
