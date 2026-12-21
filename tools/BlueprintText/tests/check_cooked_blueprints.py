"""Independent readback of cooked Blueprint fixtures through Voyage Tools."""

from dataclasses import asdict
import json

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
