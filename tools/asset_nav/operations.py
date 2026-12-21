"""Shared query declarations for structured requests and the command line."""

from dataclasses import dataclass, field
from types import SimpleNamespace
from typing import Callable

from . import compare as asset_compare, graph, logic, native, operands


def positive(value):
    number = int(value)
    if number <= 0:
        raise ValueError("Expected a positive integer")
    return number


@dataclass(frozen=True)
class Parameter:
    type: Callable = str
    help: str = ""
    default: object = None
    choices: tuple | range | None = None
    group: str | None = None
    repeat: bool = False
    positional: bool = False
    required: bool = False

    @property
    def input_type(self):
        if self.type is positive:
            return int
        if self.type is asset_compare.build_id:
            return str
        return self.type

    def validate(self, key, value):
        if self.repeat:
            if self.positional and not isinstance(value, str):
                raise ValueError(f"{key} requires a single ID")
            items = value if isinstance(value, list) else [value]
            if not items or not all(isinstance(v, str) and v for v in items):
                raise ValueError(f"{key} requires a nonempty ID or list of IDs")
            return list(items)
        if type(value) is not self.input_type:
            raise ValueError(f"{key} requires {self.input_type.__name__}")
        if self.choices is not None and value not in self.choices:
            raise ValueError(f"Invalid {key}, expected one of {list(self.choices)}")
        return self.type(value)


@dataclass
class Operation:
    description: str
    names: tuple
    parameters: dict = field(default_factory=dict)

    def option(self, name, **kwargs):
        self.parameters[name] = Parameter(**kwargs)


def _operations():
    result = {}

    def command(action, description, names="", *, bounded=True):
        cmd = result[action] = Operation(description, tuple(names.split()))
        cmd.option("run", help="use a named temporary catalog for this Steam build")
        if action not in ("compare", "schema-diff", "project-diff"):
            if action not in ("projects", "project-users"):
                cmd.option("mod", repeat=True, group="source", help="select a mod snapshot (repeatable)")
                cmd.option("all_mods", type=bool, group="source", help="use every indexed mod for this build")
            if action not in ("mods", "mod-users", "paks", "pak-search", "registry"):
                cmd.option("project", repeat=True, group="source", help="select a saved project (repeatable)")
        if bounded:
            cmd.option("limit", type=positive, help="maximum rows to return (default 20)")
        return cmd

    command("projects", "List source coverage, marked stubs and shared project paths", bounded=False)
    users = command("project-users", "Find consumers in saved projects", "asset", bounded=False)
    users.option("depth", type=positive, default=1)
    inventory = command("project-diff", "Compare a project's package paths with a cooked mod", bounded=False)
    inventory.option("project", positional=True, required=True, repeat=True)
    inventory.option("cooked", positional=True)
    command("mods", "List indexed mods, stock overrides, conflicts and direct cross-mod references", bounded=False)
    paks = command("paks", "Find mounted PAK files and their providers in stock and selected mods")
    paks.option("fragment", positional=True, help="case-insensitive part of the mounted file path")
    paks.option("conflicts", type=bool, group="match", help="paths shared by different mods (default all mods)")
    paks.option("overrides", type=bool, group="match", help="mod paths also supplied by stock (default all mods)")
    content = command("pak-search", "Search INI settings, JSON, plugin descriptors and localized strings in PAK files")
    content.option("text", positional=True, help="case-insensitive substring of a key, context or value")
    content.option("file", help="mounted path fragment")
    content.option("format", choices=("ini", "json", "plugin", "locres"), help="restrict the file format")
    content.option("key", help="exact key (case-insensitive for INI)")
    content.option("section", help="exact INI section, case-insensitive")
    content.option("namespace", help="exact localization namespace")
    content.option("culture", help="localization directory, for example ru or en")
    content.option("full", type=bool, help="include long strings in full")
    registry = command("registry", "Find AssetRegistry.bin registrations, primary IDs and cooked package providers")
    registry.option("fragment", positional=True, help="substring of the registered object path or primary ID")
    registry.option("package", help="exact package path or leaf name, including packages with no registration")
    registry.option("primary", help="exact primary asset ID in Type:Name form")
    registry.option("type", help="exact PrimaryAssetType tag")
    registry.option("asset_class", help="exact registry asset class")
    registry.option("conflicts", type=bool, help="primary IDs assigned to different objects (default all mods)")
    registry.option("full", type=bool, help="include all decoded registry tags")
    consumers = command("mod-users", "Find possible mod consumers across all indexed providers", "asset", bounded=False)
    consumers.option("depth", type=positive, default=1, help="maximum reference hops (default 1)")

    command("find", "Find packages by name or path fragment", "fragment")
    diff = command("compare", "Compare retained Steam builds and identify mod review candidates")
    layout = command("schema-diff", "Compare reviewed USMAP class and struct layouts across Steam builds")
    for cmd in (diff, layout):
        cmd.option("before", positional=True, required=True, type=asset_compare.build_id, help="baseline Steam build ID")
        cmd.option("after", positional=True, type=asset_compare.build_id, help="target Steam build ID (default installed)")
    layout.option("type", help="one exact USMAP class or struct name, including unchanged types")
    layout.option("users", type=bool, help="trace selected or changed schemas to retained stock exports")
    diff.option("package", help="restrict to one package in either catalog")
    diff.option("depth", type=int, choices=range(4), default=1,
                help="stock dependency hops from mod references (0 to 3, default 1)")
    command("view", "Write a standalone English HTML snapshot", "asset", bounded=False)
    command("unresolved", "List references to missing targets", "asset")
    command("evidence", "Show the fields behind a direct link", "source destination")
    for action, title in (("refs", "Follow outgoing references"), ("users", "Find consumers"),
                          ("path", "Find a shortest directed path")):
        route = action == "path"
        cmd = command(action, title, "source destination" if route else "asset", bounded=not route)
        cmd.option("depth", type=positive, default=6 if route else 1, help=f"maximum hops (default {6 if route else 1})")
        cmd.option("kind", choices=graph.KINDS, help="restrict every hop to one kind")

    for action, title in (("objects", "List readable exports"), ("props", "List effective serialized fields"),
                          ("get", "Trace a property through its templates"), ("search", "Find effective values")):
        names = {"get": "asset property", "search": "property"}.get(action, "asset")
        cmd = command(action, title, names, bounded=action != "get")
        cmd.option("type", help="filter by export type")
        if action != "objects":
            cmd.option("full", type=bool, help="include large values in full")
        if action == "search":
            cmd.option("value", help="match a JSON value or a plain string")
            cmd.option("local", group="match", type=bool, help="only explicit declarations")
            cmd.option("overrides", group="match", type=bool, help="only declarations shadowing a known value")
        else:
            cmd.option("export", group="selector", type=int, help="zero-based export index")
            cmd.option("object", group="selector", help="exact object name")
            cmd.option("cdo", group="selector", type=bool, help="select the class default object")

    logic.arguments(command)
    operands.arguments(command)
    native.arguments(command)
    access = command("access", "Find candidate instance paths from a Blueprint to a nested widget",
                     "root_package target_package")
    access.option("depth", type=positive, default=4, help="maximum field accesses (default 4)")

    return result


OPERATIONS = _operations()


def describe():
    """Return a detached, JSON-compatible description of the available queries."""
    result = {}
    for action, spec in OPERATIONS.items():
        fields = {key: dict(type="string", required=True) for key in spec.names}
        for key, param in spec.parameters.items():
            kind = {str: "string", int: "integer", bool: "boolean"}[param.input_type]
            info = fields[key] = dict(type=kind, required=param.required, help=param.help)
            if param.repeat and not param.positional:
                info["repeatable"] = True
            if param.group:
                info["exclusiveGroup"] = param.group
            if param.choices is not None:
                info["choices"] = list(param.choices)
            if param.type is positive:
                info["minimum"] = 1
            if param.default is not None:
                info["default"] = param.default
        result[action] = dict(description=spec.description, parameters=fields)
    return result


def request_from_args(args):
    """Translate CLI positionals and selectors to the public query contract."""
    spec = OPERATIONS[args.action]
    request = dict(op=args.action)
    if spec.names:
        request.update(zip(spec.names, args.names, strict=True))
    for key, param in spec.parameters.items():
        value = getattr(args, key)
        if value is not None and value is not False:
            request[key] = value[0] if param.positional and param.repeat else value
    return request


def parse_request(request):
    """Bind typed input directly, without shell quoting or process-wide parser exits."""
    if not isinstance(request, dict) or not isinstance(request.get("op"), str):
        raise ValueError("Expected an AssetNav request with a string op")
    action = request["op"]
    spec = OPERATIONS.get(action)
    if not spec:
        raise ValueError(f"Unknown AssetNav query {action!r}")
    unknown = request.keys() - {"op", *spec.names, *spec.parameters}
    if unknown:
        raise ValueError(f"Unknown parameters for {action}: {', '.join(sorted(map(str, unknown)))}")

    args = SimpleNamespace(action=action, limit=None, kind=None, depth=None, full=False)
    if spec.names:
        args.names = []
        for key in spec.names:
            value = request.get(key)
            if not isinstance(value, str) or not value:
                raise ValueError(f"{action} requires a nonempty {key}")
            args.names.append(value)
    groups = {}
    for key, param in spec.parameters.items():
        if key not in request:
            if param.required:
                raise ValueError(f"{action} requires {key}")
            value = False if param.type is bool else param.default
        else:
            value = param.validate(key, request[key])
            if param.group and value is not False:
                if param.group in groups:
                    raise ValueError(f"Cannot combine {groups[param.group]} and {key}")
                groups[param.group] = key
        setattr(args, key, value)
    return args
