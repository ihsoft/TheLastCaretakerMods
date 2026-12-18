"""Supplement an imported reflected enum omitted by the shipping target."""

import re

from .mapping_exe import enum_entries
from .native import read
from .paths import ToolPaths
from .reflection import EnumDefinition


COMPARISON = "/Script/FunctionalTesting.EComparisonMethod"
HEADER = "Source/Developer/FunctionalTesting/Classes/FunctionalTest.h"


def comparison_method(source):
    # Only handle the plain, implicit uint8 declaration in FunctionalTest.h.
    # Do not silently renumber entries after a change to explicit values or UHT metadata.
    source = re.sub(r"//[^\n]*|/\*.*?\*/", "", source, flags=re.S)
    matches = re.findall(r"UENUM\s*\(\s*BlueprintType\s*\)\s*enum\s+class\s+"
                         r"EComparisonMethod\s*:\s*uint8\s*\{([^{}]*)\}\s*;", source)
    if len(matches) != 1:
        raise ValueError(f"Review {COMPARISON} declaration in {HEADER}")
    labels = [s.strip() for s in matches[0].strip().removesuffix(",").split(",")]
    if (len(labels) != len(set(labels)) or len(labels) > 255
            or not all(re.fullmatch(r"[A-Za-z_]\w*", s) for s in labels)):
        raise ValueError(f"Review {COMPARISON} entries in {HEADER}")
    package, name = COMPARISON.split(".")
    raw = [(i, f"{name}::{label}") for i, label in enumerate(labels)]
    return EnumDefinition(name, enum_entries(name, raw, 0, package, set()), package, 0)


def supplement(native, imports, engine):
    if COMPARISON not in imports or any(f"{e.package}.{e.name}" == COMPARISON
                                        for e in native.enum_definitions):
        return (), {}
    root = ToolPaths.load().require("engine_root") / "Engine"
    version = read(root / "Build/Build.version")
    actual = f"{version['MajorVersion']}.{version['MinorVersion']}"
    if actual != engine:
        raise ValueError(f"{COMPARISON} requires UE {engine} sources, found {actual} in {root}")
    enum = comparison_method((root / HEADER).read_text(encoding="utf-8-sig"))
    evidence = dict(header=HEADER, version=f"{actual}.{version['PatchVersion']}",
                    changelist=version["Changelist"])
    return (enum,), {COMPARISON: evidence}
