"""Inspect game names, references and member offsets in the shipping executable."""
import argparse
import json
from pathlib import Path

from tools.voyage_tools import Game, cli
from . import inspect_native_members, inspect_image


def _number(text):
    return int(text, 0)


def arguments(command):
    command.add_argument("names", nargs="*")
    command.add_argument("--rva", type=_number, action="append", default=[], help="Build-relative target address")
    command.add_argument("--limit", type=int, default=25)
    command.add_argument("--references", action="store_true", help="Include candidate references to matching strings")
    command.add_argument("--save", action="store_true", help="Keep all matching names and references under Tmp")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    arguments(actions.add_parser("names", help="Check names and address references in the installed image"))
    p = actions.add_parser("members", help="Check field offsets or a bounded instruction window")
    p.add_argument('exe')
    p.add_argument('output')
    p.add_argument('--offset', action='append', type=_number, default=[])
    p.add_argument('--start-va', type=_number)
    p.add_argument('--size', type=_number, default=512)
    a = parser.parse_args()
    if a.action == "names":
        cli.print_result(inspect_image(Game.open(), a.names, rva=a.rva, limit=a.limit,
                                       references=a.references, save=a.save))
        return
    out = Path(a.output)
    if out.exists():
        raise SystemExit('Output already exists')
    try:
        result = inspect_native_members(a.exe, offsets=a.offset, start_va=a.start_va, size=a.size)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("x", encoding="utf-8") as stream:
            json.dump({"functions": result["functions"]}, stream, indent=2)
        print(json.dumps({"output": str(out.resolve()), "functions": len(result["functions"]),
                          "candidates": result["candidates"]}))
    except (ValueError, OSError, ImportError) as error:
        p.error(str(error))


if __name__ == "__main__":
    with cli.report_errors():
        main()
