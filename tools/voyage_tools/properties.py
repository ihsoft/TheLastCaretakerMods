"""Checked stock property edits, with independent readback."""

from copy import deepcopy
from dataclasses import dataclass, field
import math
import operator
from pathlib import Path
import struct

from .assets import StockAsset, extract_packages
from .game import Game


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
    _local_vectors: bool = field(default=False, kw_only=True)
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
        if _number(value):
            if self._local_vectors:
                raise ValueError(f"Cooked override of {name} requires a local XYZ vector. "
                                 "Use import_blueprint() for numeric Blueprint edits.")
        else:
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
        if self._local_vectors and (missing_fields := missing.intersection(self._fields)):
            raise ValueError(f"Cooked override requires local vectors in {label}: {sorted(missing_fields)}. "
                             "Use import_blueprint() for inherited Blueprint edits.")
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
class AssetEdits(PropertyEdits):
    package: str
    export: str | None = None
    _components: dict[str, PropertyEdits] = field(default_factory=dict, init=False)

    def component(self, name: str) -> PropertyEdits:
        """Select the template linked to this Blueprint component variable."""
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Expected a Blueprint component name")
        if name not in self._components:
            self._components[name] = PropertyEdits(_local_vectors=self._local_vectors)
        return self._components[name]

    def _asset_owner(self, expected):
        if self.export is not None:
            owners = (obj for obj in expected if obj.get("Name") == self.export)
        elif any("RF_ClassDefaultObject" in obj.get("Flags", "").split(" | ") for obj in expected):
            owners = (obj for obj in expected if "RF_ClassDefaultObject" in obj.get("Flags", "").split(" | "))
        else:
            owners = (obj for obj in expected if self._fields.keys() <= (obj.get("Properties") or {}).keys())
        return _one(owners, f"export {self.export or self._fields.keys()} in {self.package}")

    def _resolved(self, asset, load_parent=None):
        if not (self._fields or any(e._fields for e in self._components.values())):
            raise ValueError(f"No changes declared for {self.package}")
        expected = deepcopy(asset.objects)
        targets = []
        if self._fields or self._preconditions or self.export:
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
        return names[0], expected, changes

    def resolve(self, asset: StockAsset, *, load_parent=None) -> tuple[str, list[dict]]:
        owner, expected, _ = self._resolved(asset, load_parent)
        return owner, expected


@dataclass
class AssetOverride(AssetEdits):
    """Patch only uniquely encoded, local vectors in an existing cooked package."""

    _local_vectors: bool = field(default=True, init=False)

    @property
    def destination(self) -> str:
        return self.package

    def source_recipe(self) -> dict:
        """Inputs that change the prepared stock package or its stock checks."""
        # Distinguish local writes from older cached recipes that could add inherited fields.
        recipe = dict(source=self.package, destination=self.destination, export=self.export,
                      preconditions=self._preconditions, localVectors=self._fields)
        if self._components:
            recipe["components"] = {name: dict(preconditions=edit._preconditions, localVectors=edit._fields)
                                    for name, edit in self._components.items()}
        return recipe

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
        return expected, self._write_vectors(asset, target, fields), False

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
