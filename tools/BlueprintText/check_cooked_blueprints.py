"""Independent readback of cooked Blueprint fixtures through Voyage Tools."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import read_cooked


EDITOR_MARKERS = ("BlueprintTextCallFunction", "/Script/BlueprintText", "BPTArgumentOverrides",
                  "BPTDeclarationDefaults", "BlueprintText.OptionalParameters")


def read_fixture(header, readback):
    package = read_cooked(header)
    text = json.dumps(asdict(package), indent=2, ensure_ascii=False)
    readback.write_text(text + "\n", encoding="utf-8")
    if package.name != "/Game/" + header.stem:
        raise ValueError(f"Unexpected package {package.name} for {header}")
    # Include unused names and imports as well as live references in the exports.
    folded = text.casefold()
    for marker in EDITOR_MARKERS:
        if marker.casefold() in folded:
            raise ValueError(f"Editor state {marker} leaked into {package.name}. See {readback}")
    return package


def _expressions(value):
    if isinstance(value, dict):
        yield value
        for child in value.values():
            yield from _expressions(child)
    elif isinstance(value, list):
        for child in value:
            yield from _expressions(child)


def check_probe(package):
    """Check compiled calls and operands from the initial, unedited argument fixture."""
    script = package.export("Probe").data["ScriptBytecode"]
    add = echo = False
    for expr in _expressions(script):
        token = expr.get("Token")
        if token not in ("EX_CallMath", "EX_VirtualFunction", "EX_LocalVirtualFunction"):
            continue
        function = expr["Function"]
        args = [param.get("Value") for param in expr["Parameters"]]
        if token == "EX_CallMath":
            if (function.get("ObjectName") == "Function'KismetMathLibrary:Add_IntInt'"
                    and function.get("ObjectPath") == "/Script/Engine" and args == [11, 1]):
                add = True
        elif function == "EchoInt" and args == [7]:
            echo = True
    if not add:
        raise ValueError("Cooked Probe lost KismetMathLibrary.Add_IntInt(11, 1)")
    if not echo:
        raise ValueError("Cooked Probe lost the EchoInt(7) declaration default")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("headers", nargs="+", type=Path)
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    for header in args.headers:
        filename = "cooked-caller.json" if header.stem == "BPTArgumentCaller" else header.stem + ".cooked.json"
        package = read_fixture(header, args.output / filename)
        if args.probe:
            check_probe(package)


if __name__ == "__main__":
    main()
