"""Refresh project DataAssets from stock and verify the cooked object graph."""

from copy import deepcopy
import json
import re
import shutil

from .assets import extract_packages, virtual_path
from .blueprint_import import _asset_file
from .properties import PropertyEdits

GENERATOR = "DataAsset"


def _soft_path(value):
    return (isinstance(value, dict) and set(value) == {"AssetPathName", "SubPathString"}
            and value["SubPathString"] == "" and isinstance(value["AssetPathName"], str))


class DataAssetEdits(PropertyEdits):
    """Edit stock references on the DataAsset's root object."""

    def redirect_map_entry(self, name, key, *, source, destination):
        """Redirect one enum-keyed reference to the same asset name in a private package."""
        for path in (source, destination):
            virtual_path(path)
        if (not name or "." in name or name in self._fields or not re.fullmatch(r"\w+::\w+", key)
                or source == destination or source.rsplit("/", 1)[1] != destination.rsplit("/", 1)[1]):
            raise ValueError(f"Expected a unique map field and a same-name redirect: {name}[{key}]")
        self._fields[name] = (key, source, destination)

    def replace(self, name, value):
        if not name or "." in name or name in self._fields:
            raise ValueError(f"Expected one declaration per direct property: {name}")
        if not isinstance(value, str) or not re.fullmatch(r"/Game/(?:\w+/)*\w+\.\w+", value, re.ASCII):
            raise ValueError(f"Expected an absolute /Game object path for {name}: {value!r}")
        self._fields[name] = value

    def resolve(self, package, objects):
        expected = deepcopy(objects)
        roots = [o for o in expected if o.get("Package") == package and o["Name"] == package.rsplit("/", 1)[1]]
        if len(roots) != 1:
            raise ValueError(f"Expected a single stock DataAsset at {package}")
        root = roots[0]
        props = root.get("Properties", {})
        self._check_preconditions({k: v["AssetPathName"] if _soft_path(v) else v
                                   for k, v in props.items()}, package)
        edits = []
        for name, value in self._fields.items():
            if isinstance(value, tuple):
                key, src, dst = value
                matches = [row["Value"] for row in props.get(name, []) if row["Key"] == key]
                if (len(matches) != 1 or not isinstance(matches[0], dict)
                        or matches[0].get("ObjectPath") != src + ".0"
                        or not matches[0].get("ObjectName", "").endswith("'" + src.rsplit("/", 1)[1] + "'")):
                    raise ValueError(f"Expected a single reference to {src} at {package}.{name}[{key}]")
                matches[0]["ObjectPath"] = dst + ".0"
                edits.append(dict(owner=dict(kind="dataAsset"), property=name, mapKey=key,
                                  before=src, after=dst))
                continue
            if not _soft_path(props.get(name)):
                raise ValueError(f"Expected a direct soft reference: {package}.{name}")
            before = props[name]["AssetPathName"]
            if before != value:
                edits.append(dict(owner=dict(kind="dataAsset"), property=name, before=before, after=value))
                props[name]["AssetPathName"] = value
        return expected, json.dumps(dict(schema=1, edits=edits)) if edits else ""


def pending_data_assets(rows, build, targets, adopt=()):
    names = {p.casefold(): p for p in rows}
    needed = set()
    for p in targets:
        if names.get(p.casefold(), p) != p:
            raise ValueError(f"DataAsset path differs only by case: {p}")
        row = rows.get(p)
        if row is None:
            if p in adopt:
                raise ValueError(f"Cannot adopt a missing DataAsset: {p}")
            needed.add(p)
            continue
        if row["role"] != "unclassified" or not row.get("dataAsset"):
            raise ValueError(f"Expected a project DataAsset at {p}")
        owner, stamp = row.get("generator"), row.get("build")
        if not owner and not stamp:
            if p not in adopt:
                raise ValueError(f"Unmanaged DataAsset {p}. Review and use mod.adopt_data_assets(package) once.")
            needed.add(p)
        elif owner != GENERATOR or not stamp or not stamp.isascii() or not stamp.isdecimal() or p in adopt:
            raise ValueError(f"Conflicting or invalid DataAsset metadata: {p}")
        elif stamp != build:
            needed.add(p)
    return needed


def prepare_data_assets(mod, game, project, work, needed):
    if not needed:
        return {}, {}
    from .project import enable_cooked_content
    enable_cooked_content(project)
    requests, expected = {}, {}
    for package, source in extract_packages(game, work / "stock", sorted(needed)).items():
        expected[package], history = mod._data_imports[package].resolve(package, source.objects)
        scratch = "/Game/VoyageToolsStock/" + package[6:]
        target = _asset_file(project, scratch)
        target.parent.mkdir(parents=True, exist_ok=True)
        for part in (source.header, source.export):
            with target.with_suffix(part.suffix).open("xb") as dest:
                with part.open("rb") as src:
                    shutil.copyfileobj(src, dest)
        requests[package] = dict(stock=scratch, history=history)
    return requests, expected


def verify_data_assets(game, container, expected):
    if not expected:
        return
    with game.open_assets(container) as reader:
        for package, objects in expected.items():
            actual = reader.inspect(virtual_path(package))
            if actual.status != "ok" or actual.name != package or list(actual.exports.values()) != objects:
                raise ValueError(f"Cooked DataAsset differs from the declared stock changes: {package}")
