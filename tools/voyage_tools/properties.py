"""Checked stock property edits, with independent readback."""

from copy import deepcopy
from dataclasses import dataclass, field
import json
import math
import operator
from pathlib import Path
import struct

from .native import published_binary, read, run_tool, write
from .assets import StockAsset, extract_packages, inventory, virtual_path
from .child import BlueprintChild
from .game import Game
from .relocation import Relocation


_COMPARISONS = {"==": operator.eq, "<": operator.lt, ">": operator.gt,
                "<=": operator.le, ">=": operator.ge}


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


def _vector(value):
    if isinstance(value, dict) and set(value) == set("XYZ"):
        value = tuple(value[axis] for axis in "XYZ")
    if not isinstance(value, tuple) or len(value) != 3 or not all(map(_number, value)):
        raise ValueError(f"Expected an XYZ vector, got {value!r}")
    return value


@dataclass(frozen=True)
class Replacement:
    owner: str
    name: str
    before: float | tuple
    after: float | tuple
    parent: tuple[str, str] | None


def _component_template(objects, package, name):
    nodes = (obj for obj in objects if obj.get("Type") == "SCS_Node"
             and obj.get("Properties", {}).get("InternalVariableName") == name)
    node = _one(nodes, f"Blueprint component {name!r} in {package}")
    reference = node["Properties"].get("ComponentTemplate") or {}
    path, _, slot = reference.get("ObjectPath", "").rpartition(".")
    if path != package or not slot.isdecimal() or int(slot) >= len(objects):
        raise ValueError(f"Invalid template reference for {package}.{name}: {reference}")
    template = objects[int(slot)]
    outer = (template.get("Outer") or {}).get("ObjectName", "")
    owner = outer.partition("'")[2].removesuffix("'")
    identity = f"{template.get('Type')}'{owner}:{template.get('Name')}'"
    if not owner or reference.get("ObjectName") != identity:
        raise ValueError(f"Inconsistent template reference for {package}.{name}: {reference}")
    return template


@dataclass
class PropertyEdits:
    _fields: dict = field(default_factory=dict, init=False)
    _preconditions: dict = field(default_factory=dict, init=False)

    def precondition(self, path: str, comparison=..., value=...) -> None:
        """Check the effective stock value. The two-argument form checks equality."""
        if comparison is ...:
            if value is ...:
                raise TypeError("precondition() requires a comparison value")
            comparison = "=="
        elif value is ...:
            comparison, value = "==", comparison
        if comparison not in _COMPARISONS:
            raise ValueError(f"Unknown comparison for {path}: {comparison!r}")
        if comparison != "==" and not _number(value):
            raise ValueError(f"Expected a numeric comparison bound for {path}")
        self._preconditions.setdefault(path, []).append((comparison, value))

    def replace(self, name: str, value) -> None:
        """Set a property's effective value on this object."""
        if not name or "." in name or name in self._fields:
            raise ValueError(f"Expected one declaration per direct property: {name}")
        if not _number(value):
            value = _vector(value)
        self._fields[name] = value

    def _check_preconditions(self, props, label):
        for path, conditions in self._preconditions.items():
            actual = props
            for part in path.split("."):
                if not isinstance(actual, dict) or part not in actual:
                    raise ValueError(f"Missing {label}: {path}")
                actual = actual[part]
            for comparison, bound in conditions:
                if isinstance(bound, tuple):
                    actual = _vector(actual)
                if comparison != "==" and not _number(actual):
                    raise ValueError(f"Expected a number at {label}.{path}, got {actual!r}")
                if not _COMPARISONS[comparison](actual, bound):
                    raise ValueError(f"Precondition failed for {label}.{path}: {actual!r} {comparison} {bound!r}")

    def _resolve_properties(self, obj, package, load_parent):
        label = f"{package}.{obj['Name']}"
        effective = dict(obj.get("Properties", {}))
        missing = (self._fields.keys() | {p.split(".")[0] for p in self._preconditions}) - effective.keys()
        sources = {}
        ancestor = obj
        visited = {package}
        while missing:
            if load_parent is None or "RF_ClassDefaultObject" not in ancestor.get("Flags", "").split(" | "):
                raise ValueError(f"Missing {label}: {sorted(missing)}")
            parent, name = _parent_identity(ancestor)
            if parent in visited:
                raise ValueError(f"Cyclic Blueprint inheritance at {parent}")
            visited.add(parent)
            ancestor = _one((o for o in load_parent(parent).objects if o["Name"] == name), name)
            props = ancestor.get("Properties", {})
            for key in missing.intersection(props):
                effective[key] = props[key]
                sources[key] = (parent, name)
            missing.difference_update(props)
        self._check_preconditions(effective, label)
        result = []
        for name, after in self._fields.items():
            before = effective[name]
            if isinstance(after, tuple):
                before = _vector(before)
            elif not _number(before):
                raise ValueError(f"Expected a numeric property for {label}.{name}")
            if before != after:
                result.append(Replacement(obj["Name"], name, before, after, sources.get(name)))
                obj.setdefault("Properties", {})[name] = dict(zip("XYZ", after)) if isinstance(after, tuple) else after
        return result


@dataclass
class AssetOverride(PropertyEdits):
    package: str
    export: str | None = None
    relocation: Relocation | None = None
    child: BlueprintChild | None = field(default=None, init=False)
    _components: dict[str, PropertyEdits] = field(default_factory=dict, init=False)

    @property
    def destination(self) -> str:
        return self.relocation.destination if self.relocation else self.package

    def component(self, name: str) -> PropertyEdits:
        """Select the template linked to this Blueprint component variable."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Expected a Blueprint component name")
        if name not in self._components:
            self._components[name] = PropertyEdits()
        return self._components[name]

    def source_recipe(self) -> dict:
        """Inputs that change the prepared stock package or its stock checks."""
        recipe = dict(source=self.package, destination=self.destination, export=self.export,
                      preconditions=self._preconditions, replace=self._fields)
        if self._components:
            recipe["components"] = {name: dict(preconditions=edit._preconditions, replace=edit._fields)
                                    for name, edit in self._components.items()}
        return recipe

    def require_project_child(self, *, functions: tuple[str, ...] = (), defaults: dict | None = None) -> None:
        """Verify the saved project Blueprint occupying the original package path."""
        if not self.relocation or self.child:
            raise ValueError(f"Expected one child per relocated Blueprint: {self.package}")
        self.child = BlueprintChild(self.relocation, None, functions, deepcopy(defaults or {}))

    def create_child(self, *, generator: str, project: Path | None = None, require_functions: tuple[str, ...] = (),
                     require_defaults: dict | None = None) -> None:
        """Occupy the original identity with a child of this relocated Blueprint."""
        if not self.relocation or self.child:
            raise ValueError(f"Expected one child per relocated Blueprint: {self.package}")
        self.child = BlueprintChild(self.relocation, generator, require_functions,
                                    deepcopy(require_defaults or {}), project)

    def _asset_owner(self, expected):
        if self.export is not None:
            owners = (obj for obj in expected if obj.get("Name") == self.export)
        elif any("RF_ClassDefaultObject" in obj.get("Flags", "").split(" | ") for obj in expected):
            owners = (obj for obj in expected if "RF_ClassDefaultObject" in obj.get("Flags", "").split(" | "))
        else:
            owners = (obj for obj in expected if self._fields.keys() <= (obj.get("Properties") or {}).keys())
        return _one(owners, f"export {self.export or self._fields.keys()} in {self.package}")

    def _resolved(self, asset, load_parent=None):
        if not (self._fields or self.relocation or any(e._fields for e in self._components.values())):
            raise ValueError(f"No changes declared for {self.package}")
        expected = deepcopy(asset.objects)
        targets = []
        if self._fields or self._preconditions or self.relocation or self.export:
            targets.append((self._asset_owner(expected), self))
        for name, edits in self._components.items():
            targets.append((_component_template(expected, self.package, name), edits))

        # Read every precondition against the original data. Each template has one writer.
        names = [obj["Name"] for obj, edits in targets]
        if len(set(names)) != len(names):
            raise ValueError(f"Overlapping export selections in {self.package}: {names}")
        changes = []
        for obj, edits in targets:
            changes.extend(edits._resolve_properties(obj, self.package, load_parent))
        if self.relocation:
            self.relocation.expected_exports(expected)
        return names[0], expected, changes

    def resolve(self, asset: StockAsset, *, load_parent=None) -> tuple[str, list[dict]]:
        owner, expected, _ = self._resolved(asset, load_parent)
        return owner, expected

    def write(self, asset: StockAsset, target: Path, workspace: Path, *, game: Game | None = None):
        parents = {}

        def load_parent(package):
            if game is None:
                raise ValueError(f"An installed game is required to resolve {package}")
            if package not in parents:
                folder = workspace.parent / (workspace.name + "-parents") / str(len(parents))
                parent = extract_packages(game, folder, [package])[package]
                if parent.mappings != asset.mappings:
                    raise ValueError(f"Different mappings for {asset.package} and {package}")
                parents[package] = parent
            return parents[package]

        _, expected, fields = self._resolved(asset, load_parent)
        target.parent.mkdir(parents=True, exist_ok=True)
        vector_only = not self.relocation and all(isinstance(f.after, tuple) and not f.parent for f in fields)
        if vector_only:
            changes = self._write_vectors(asset, target, fields)
        else:
            changes = self._write_document(asset, fields, target, workspace, game, parents)
        needs_metadata = not vector_only or any(
            not isinstance(value, tuple) for edits in (self, *self._components.values())
            for value in edits._fields.values())
        return expected, changes, needs_metadata

    def _write_vectors(self, asset, target, fields):
        source = asset.read_export()
        data = bytearray(source)
        ranges = []
        changes = []
        for edit in fields:
            name, before, after = edit.name, edit.before, edit.after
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

    def _write_document(self, asset, fields, target, workspace, game, parents):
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
        if self.relocation:
            if game is None:
                raise ValueError("An installed game is required to check the destination")
            virtual = virtual_path(self.destination).rsplit(".", 1)[0].casefold()
            if any(p.rsplit(".", 1)[0].casefold() == virtual for p in inventory(game, workspace / "inventory")):
                raise ValueError(f"Relocation would overwrite stock package {self.destination}")
        exports = document["Exports"]
        changes = []
        parent_docs = {}
        for edit in fields:
            obj = _one((o for o in exports if o["ObjectName"] == edit.owner), edit.owner)
            source = obj
            if edit.parent:
                package, parent_name = edit.parent
                if package not in parent_docs:
                    parent_docs[package] = decode(f"parent-document-{len(parent_docs)}", parents[package].header)
                source = _one((o for o in parent_docs[package]["Exports"] if o["ObjectName"] == parent_name), parent_name)
            changes.append(self._write_field(obj, source, edit))
        if self.relocation:
            self.relocation.rename_document(document)
            changes.append(dict(operation="relocate", destination=self.destination))
        changed.write_text(json.dumps(document, allow_nan=False), encoding="utf-8")
        convert("encode", "fromjson", changed, target.with_suffix(".uasset"), asset.mappings, "5.8")
        return changes

    @staticmethod
    def _write_field(obj, source, edit):
        prop = _one((p for p in source["Data"] if p["Name"] == edit.name), edit.name)
        if edit.parent:
            if any(p["Name"] == edit.name for p in obj["Data"]):
                raise ValueError(f"{edit.owner} already serializes {edit.name}")
            prop = deepcopy(prop)
        if isinstance(edit.after, tuple):
            if prop.get("StructType") != "Vector" or len(prop["Value"]) != 1:
                raise ValueError(f"Expected FVector {edit.owner}.{edit.name}")
            vector = prop["Value"][0]
            if "VectorPropertyData," not in vector["$type"] or _vector(vector["Value"]) != edit.before:
                raise ValueError(f"Unexpected vector data for {edit.owner}.{edit.name}")
            vector["Value"].update(zip("XYZ", edit.after))
        else:
            if "FloatPropertyData," not in prop["$type"] or not _number(prop["Value"]) or prop["Value"] != edit.before:
                raise ValueError(f"Expected FloatProperty {edit.owner}.{edit.name} = {edit.before}")
            prop["Value"] = float(edit.after)
        change = dict(export=edit.owner, property=edit.name, before=edit.before, after=edit.after)
        if edit.parent:
            obj["Data"].append(prop)
            change.update(operation="add", parent=edit.parent[0])
        return change
