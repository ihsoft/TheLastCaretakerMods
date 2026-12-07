"""Checked stock property edits, with independent readback."""

from copy import deepcopy
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import struct

from .native import published_binary, read, run_tool, write
from .assets import StockAsset, extract_packages, inventory, virtual_path
from .child import BlueprintChild
from .game import Game
from .relocation import Relocation


def _number(value):
    return type(value) in (float, int) and math.isfinite(value)


def _one(items, label):
    matches = list(items)
    if len(matches) != 1:
        raise ValueError(f"Expected exactly one {label}, found {len(matches)}")
    return matches[0]


def _parent_identity(owner: dict) -> tuple[str, str]:
    template = owner.get("Template") or {}
    package, _, index = template.get("ObjectPath", "").rpartition(".")
    parent_type = package.rsplit("/", 1)[-1] + "_C"
    name = "Default__" + parent_type
    if ("RF_ClassDefaultObject" not in owner.get("Flags", "").split(" | ")
            or not package.startswith("/Game/") or not index.isdecimal()
            or template.get("ObjectName") != f"{parent_type}'{name}'"):
        raise ValueError(f"Expected a direct Blueprint parent template for {owner.get('Name')}")
    return package, name


def _float_field(obj: dict, name: str, expected: float) -> dict:
    prop = _one((p for p in obj["Data"] if p["Name"] == name), name)
    if ("FloatPropertyData," not in prop["$type"] or not _number(prop["Value"])
            or prop["Value"] != expected):
        raise ValueError(f"Expected FloatProperty {obj['ObjectName']}.{name} = {expected}")
    return prop


@dataclass
class AssetOverride:
    package: str
    export: str | None = None
    relocation: Relocation | None = None
    child: BlueprintChild | None = field(default=None, init=False)
    _fields: dict = field(default_factory=dict, init=False)
    _additions: dict = field(default_factory=dict, init=False)
    _requirements: dict = field(default_factory=dict, init=False)

    @property
    def destination(self) -> str:
        return self.relocation.destination if self.relocation else self.package

    def require(self, path: str, value) -> None:
        self._requirements[path] = value

    def create_child(self, *, generator: str, require_functions: tuple[str, ...] = ()) -> None:
        """Occupy the original identity with a child of this relocated Blueprint."""
        if not self.relocation or self.child:
            raise ValueError(f"Expected one child per relocated Blueprint: {self.package}")
        self.child = BlueprintChild(self.relocation, generator, require_functions)

    def _check_name(self, name: str) -> None:
        if not name or "." in name or name in self._fields or name in self._additions:
            raise ValueError(f"Expected one declaration per direct property: {name}")

    def add(self, name: str, *, inherited: float, value: float) -> None:
        """Add a local override only if the direct parent supplies the expected float."""
        self._check_name(name)
        if not _number(inherited) or not _number(value):
            raise ValueError(f"Expected numeric inherited and local values for {name}")
        self._additions[name] = (inherited, value)

    def replace(self, name: str, *, expect, value) -> None:
        self._check_name(name)
        if isinstance(expect, tuple) and isinstance(value, tuple):
            valid = len(expect) == len(value) == 3 and all(map(_number, expect + value))
        else:
            valid = _number(expect) and _number(value)
        if not valid or expect == value:
            raise ValueError(f"Expected distinct numeric values or XYZ triples for {name}")
        self._fields[name] = (expect, value)

    def resolve(self, asset: StockAsset) -> tuple[str, list[dict]]:
        if not self._fields and not self._additions and not self.relocation:
            raise ValueError(f"No changes declared for {self.package}")
        expected = deepcopy(asset.objects)
        if self.export is not None:
            owners = (obj for obj in expected if obj.get("Name") == self.export)
        elif self._additions or not self._fields:
            owners = (obj for obj in expected if "RF_ClassDefaultObject" in obj.get("Flags", "").split(" | "))
        else:
            owners = (obj for obj in expected if self._fields.keys() <= (obj.get("Properties") or {}).keys())
        owner = _one(owners, f"export {self.export or self._fields.keys()} in {self.package}")
        props = owner.setdefault("Properties", {}) if self._additions else owner.get("Properties", {})
        if self._additions:
            _parent_identity(owner)
            for name in self._additions:
                if name in props:
                    raise ValueError(f"{self.package} already defines {name} locally")
        for path, required in self._requirements.items():
            current = props
            for part in path.split("."):
                if not isinstance(current, dict) or part not in current:
                    raise ValueError(f"Missing {self.package}: {path}")
                current = current[part]
            if current != required:
                raise ValueError(f"Unexpected {self.package}: {path} = {current!r}")
        for name, (before, after) in self._fields.items():
            original = props.get(name)
            if isinstance(before, tuple):
                if not isinstance(original, dict) or set(original) != set("XYZ"):
                    raise ValueError(f"Expected an XYZ vector for {self.package}: {name}")
                original = tuple(original[k] for k in "XYZ")
                if not all(map(_number, original)):
                    raise ValueError(f"Invalid vector for {self.package}: {name}")
                after = dict(zip("XYZ", after))
            elif not _number(original):
                raise ValueError(f"Expected a numeric property for {self.package}: {name}")
            if original != before:
                raise ValueError(f"Expected {self.package} {name} = {before!r}, got {original!r}")
            props[name] = after
        for name, (_, value) in self._additions.items():
            props[name] = float(value)
        owner_name = owner["Name"]
        if self.relocation:
            self.relocation.expected_exports(expected)
        return owner_name, expected

    def write(self, asset: StockAsset, target: Path, workspace: Path, *, game: Game | None = None):
        owner, expected = self.resolve(asset)
        target.parent.mkdir(parents=True, exist_ok=True)
        vector_only = not (self._additions or self.relocation) and all(
            isinstance(before, tuple) for before, _ in self._fields.values())
        if vector_only:
            changes = self._write_vectors(asset, target)
        else:
            if any(isinstance(before, tuple) for before, _ in self._fields.values()):
                raise ValueError("Vector edits cannot be combined with structural edits")
            changes = self._write_document(asset, owner, target, workspace, game)
        return expected, changes, not vector_only

    def _write_vectors(self, asset, target):
        source = asset.read_export()
        data = bytearray(source)
        ranges = []
        changes = []
        for name, (before, after) in self._fields.items():
            needle = struct.pack("<3d", *before)
            start = source.find(needle)
            if start < 0 or source.find(needle, start + 1) != -1:
                raise ValueError(f"Expected one serialized vector for {asset.package}: {name}")
            end = start + len(needle)
            if any(start < b and a < end for a, b in ranges):
                raise ValueError(f"Overlapping vectors for {asset.package}: {name}")
            ranges.append((start, end))
            for i, axis in enumerate("XYZ"):
                if before[i] != after[i]:
                    offset = start + 8 * i
                    struct.pack_into("<d", data, offset, after[i])
                    changes.append(dict(property=f"{name}.{axis}", before=before[i],
                                        after=after[i], exportByteOffset=offset))
        for ext, content in ((".uasset", asset.header.read_bytes()), (".uexp", data)):
            file = target.with_suffix(ext)
            with file.open("xb") as stream:
                stream.write(content)
            if file.read_bytes() != content:
                raise ValueError(f"Staged bytes differ for {file}")
        return changes

    def _write_document(self, asset, owner, target, workspace, game):
        workspace.mkdir()
        changed = workspace / "changed.json"
        gui = published_binary("UAssetGUI")

        def convert(name, *args):
            run_tool(workspace / name, gui, "--portable", *args, memory=2048)

        def decode(name, source):
            path = workspace / f"{name}.json"
            convert(name, "tojson", source, path, "5.8", asset.mappings)
            data = read(path)
            if "SpecifiedEngineVersion" in data or any("RawExport" in o["$type"] for o in data["Exports"]):
                raise ValueError(f"Unparsed export or leaked engine hint in {path}")
            return data

        before = (asset.header.read_bytes(), asset.read_export())
        document = decode("original", asset.header)
        for name, extra in (("unchanged", {}), ("obsolete-hint", {"SpecifiedEngineVersion": "VER_UE5_7"})):
            source = workspace / f"{name}.json"
            output = source.with_suffix(".uasset")
            write(source, document | extra)
            convert(name, "fromjson", source, output, asset.mappings, "5.8")
            reopened = decode(name + "-reopened", output)
            if (output.with_suffix(".uexp").read_bytes() != before[1]
                    or any(reopened[k] != document[k] for k in ("ObjectVersion", "ObjectVersionUE5",
                                                                "CustomVersionContainer"))):
                raise ValueError(f"Stock roundtrip changed payload or versions: {output}")
        if before != (asset.header.read_bytes(), asset.read_export()):
            raise ValueError(f"Source changed during roundtrip: {asset.header}")
        if self._additions:
            if game is None:
                raise ValueError("An installed game is required to resolve the parent")
            child = _one((o for o in asset.objects if o["Name"] == owner), owner)
            package, parent_name = _parent_identity(child)
            parent = extract_packages(game, workspace / "parent", [package])[package]
            if parent.mappings != asset.mappings:
                raise ValueError(f"Different mappings for {asset.package} and {package}")
            self._check_parent(parent, parent_name)
            parent_doc = decode("parent-document", parent.header)
        if self.relocation:
            if game is None:
                raise ValueError("An installed game is required to check the destination")
            virtual = virtual_path(self.destination).rsplit(".", 1)[0].casefold()
            if any(p.rsplit(".", 1)[0].casefold() == virtual for p in inventory(game, workspace / "inventory")):
                raise ValueError(f"Relocation would overwrite stock package {self.destination}")
        exports = document["Exports"]
        obj = _one((obj for obj in exports if obj["ObjectName"] == owner), owner)
        changes = []
        for name, (before, after) in self._fields.items():
            prop = _float_field(obj, name, before)
            prop["Value"] = float(after)
            changes.append(dict(export=owner, property=name, before=before, after=after))
        if self._additions:
            base = _one((o for o in parent_doc["Exports"] if o["ObjectName"] == parent_name), parent_name)
            changes.extend(self._add_floats(obj, base, package))
        if self.relocation:
            self.relocation.rename_document(document)
            changes.append(dict(operation="relocate", destination=self.destination))
        changed.write_text(json.dumps(document, allow_nan=False), encoding="utf-8")
        convert("encode", "fromjson", changed, target.with_suffix(".uasset"), asset.mappings, "5.8")
        return changes

    def _check_parent(self, parent, name):
        base = _one((o for o in parent.objects if o["Name"] == name), name)
        for field_name, (inherited, _) in self._additions.items():
            value = base.get("Properties", {}).get(field_name)
            if not _number(value) or value != inherited:
                raise ValueError(f"Expected inherited {parent.package}.{field_name} = {inherited}, got {value!r}")

    def _add_floats(self, obj, base, package):
        changes = []
        for name, (inherited, value) in self._additions.items():
            if any(p["Name"] == name for p in obj["Data"]):
                raise ValueError(f"{obj['ObjectName']} already serializes {name}")
            prop = deepcopy(_float_field(base, name, inherited))
            prop["Value"] = float(value)
            obj["Data"].append(prop)
            changes.append(dict(export=obj["ObjectName"], property=name, operation="add",
                                parent=package, inherited=inherited, after=value))
        return changes
