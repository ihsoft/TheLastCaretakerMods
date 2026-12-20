"""Schema-backed validation of distributed INI files."""

from dataclasses import dataclass
import json
from pathlib import Path
import re
import math
import struct

from .build import _check_path


def ini_source(ini, schema) -> Path | None:
    if ini is None and schema is None:
        return None
    if not isinstance(ini, (str, Path)):
        raise ValueError("Expected a mod-relative path to the distributed INI")
    path = Path(ini)
    if path.anchor or ".." in path.parts or path.suffix.lower() != ".ini" or ":" in str(path):
        raise ValueError(f"Expected a mod-relative INI path: {ini}")
    return path


def stage_ini(run, layout, ini, schema, validation):
    """Ship the author's complete flat or sectioned INI at its runtime destination."""
    if not layout.settings:
        return
    source = run.mod / ini
    _check_path(run.mod, source)
    content = source.read_bytes()
    if schema is not None:
        settings = IniSettings(run.mod, schema, ini)
        report = settings.validate(content=content)
        validation["validatedSettingsCount"] = report["settingsCount"]
        validation["settingsSchema"] = settings.schema.relative_to(run.mod).as_posix()
    name = layout.name + ".ini"
    (run.output / name).write_bytes(content)
    validation["runtimeIni"] = layout.destination(name)


@dataclass(frozen=True)
class IniSettings:
    mod: Path
    filename: str
    source: Path

    def __post_init__(self):
        if not isinstance(self.filename, str) or not re.fullmatch(r"[\w.-]+\.json", self.filename):
            raise ValueError(f"Expected a schema filename under Settings: {self.filename!r}")

    @property
    def schema(self) -> Path:
        return self.mod / "Settings" / self.filename

    @property
    def ini(self) -> Path:
        return self.mod / self.source

    def _check_files(self) -> None:
        for path in (self.schema, self.ini):
            _check_path(self.mod.parent, path)
            if not path.is_file():
                raise FileNotFoundError(path)

    def check_inputs(self) -> None:
        self._check_files()
        _schema(self.schema)

    def validate(self, *, content: bytes | None = None) -> dict:
        self._check_files()
        return validate_settings(self.schema, self.ini, content=content)


@dataclass(frozen=True)
class Setting:
    """One schema entry with its independent fallback and decoded shipped value."""
    id: str
    key: str
    runtime_name: str
    field: str
    type: str
    default: bool | float | int | str | None
    value: bool | float | int | str
    raw: str
    storage: str | None
    minimum: float | None
    maximum: float | None
    section: str = ""


def _double(text: str) -> float:
    value = float(text)
    if not math.isfinite(value) or value == 0 and re.search("[1-9]", text.lower().split("e")[0]):
        raise ValueError(f"Number outside double range: {text}")
    return value


def _schema(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8-sig"), parse_float=_double, parse_constant=_double)
    if not isinstance(data, dict) or type(data.get("schemaVersion")) is not int or data["schemaVersion"] != 2:
        raise ValueError(f"Expected a version 2 settings schema: {path}")
    return data


def _declarations(schema: dict) -> list:
    if set(schema) == {"schemaVersion", "settings"}:
        return schema["settings"]
    if set(schema) != {"schemaVersion", "groups"} or not isinstance(schema["groups"], list):
        raise ValueError("Expected settings or groups in the settings schema")
    items = []
    for group in schema["groups"]:
        if (not isinstance(group, dict) or set(group) - {"id", "settings", "comments"}
                or not isinstance(group.get("id"), str)
                or not re.fullmatch(r"[a-zA-Z_-][a-zA-Z0-9_-]*", group["id"])
                or not isinstance(group.get("settings"), list)):
            raise ValueError(f"Invalid settings group: {group}")
        items.extend(group["settings"])
    return items


def read_settings(schema: Path, ini: Path, *, content: bytes | None = None) -> tuple[Setting, ...]:
    """Check the exact shipped bytes. Keys and comparisons are local to one section."""
    data = _schema(schema)
    templates = data.get("sections", [])
    rules = _section_rules(templates) if "sections" in data else []
    sections = _ini(ini, ini.read_bytes() if content is None else content)
    global_values = sections.pop("")
    if data.keys() == {"schemaVersion", "sections"}:
        if global_values:
            raise ValueError(f"Unknown global INI keys: {list(global_values)}")
        entries = []
    else:
        declarations = _declarations({k: v for k, v in data.items() if k not in {"sections", "lessThan"}})
        entries = _entries(declarations, global_values, "", _order(data, declarations))

    missing = {index for _, index, _ in rules}
    for name, values in sections.items():
        if not rules:
            raise ValueError(f"Unexpected section [{name}] in flat INI: {ini}")
        matches = [(index, order) for pattern, index, order in rules if pattern.fullmatch(name)]
        if len(matches) != 1:
            raise ValueError(f"Expected exactly one matching rule for [{name}], found {len(matches)}")
        index, order = matches[0]
        missing.discard(index)
        try:
            entries.extend(_entries(templates[index]["settings"], values, name, order))
        except ValueError as error:
            raise ValueError(f"[{name}] {error}") from error
    if missing:
        expected = [pattern.pattern for pattern, index, _ in rules if index in missing]
        raise ValueError(f"Missing required INI sections matching {expected}")
    return tuple(entries)


def _section_rules(templates):
    if not isinstance(templates, list) or not templates:
        raise ValueError("Expected a nonempty array of section templates")
    rules = []
    for index, template in enumerate(templates):
        if (not isinstance(template, dict) or template.keys() != {"settings", "rules"}
                or not isinstance(template["rules"], list) or not template["rules"]):
            raise ValueError(f"Invalid section template: {template}")
        for rule in template["rules"]:
            if (not isinstance(rule, dict) or rule.keys() - {"pattern", "lessThan"}
                    or not isinstance(rule.get("pattern"), str) or not rule["pattern"]):
                raise ValueError(f"Invalid section rule: {rule}")
            try:
                pattern = re.compile(rule["pattern"])
            except re.error as error:
                raise ValueError(f"Invalid section pattern {rule['pattern']!r}: {error}") from error
            rules.append((pattern, index, _order(rule, template["settings"])))
    return rules


def _order(rule, items):
    """Check numeric references even for rules unused by the shipped file."""
    if "lessThan" not in rule:
        return None
    order = rule["lessThan"]
    if not isinstance(items, list):
        raise ValueError("Expected a settings array")
    numeric = [item.get("key", item.get("id", item.get("runtimeName"))) for item in items
               if isinstance(item, dict) and item.get("type") == "number"]
    if (not isinstance(order, list) or len(order) != 2 or order[0] == order[1]
            or not all(isinstance(key, str) and key in numeric for key in order)):
        raise ValueError(f"lessThan requires two distinct numeric keys: {order}")
    return order


def _entries(items, values, section, order):
    if not isinstance(items, list) or not items:
        raise ValueError("Expected a nonempty settings array")
    ids, runtime_names = set(), set()
    entries = []
    for item in items:
        if (not isinstance(item, dict) or "type" not in item or (not section and "default" not in item)
                or item.keys() - {"type", "default", "key", "id", "field", "runtimeName",
                                  "minimum", "maximum", "storage"}):
            raise ValueError(f"Invalid setting declaration: {item}")
        identifier = item.get("id", item.get("key", item.get("runtimeName", "")))
        key = item.get("key", identifier)
        runtime = item.get("runtimeName", identifier)
        field = item.get("field", identifier)
        pattern = r"[A-Za-z_][A-Za-z0-9_]*"
        if (not all(isinstance(x, str) for x in (identifier, key, runtime, field))
                or not re.fullmatch(pattern, identifier) or identifier in ids
                or identifier in {"Settings", "FSetting", "ESettingType", "ENumberStorage"}
                or not re.fullmatch(f"{pattern}(?:::{pattern})?", field) or key not in values):
            raise ValueError(f"Missing, duplicate or invalid setting: {key}")
        ids.add(identifier)
        if "::" in field:
            if "runtimeName" in item:
                raise ValueError(f"External field with runtimeName: {key}")
        elif not re.fullmatch(pattern, runtime) or runtime.casefold() in runtime_names:
            raise ValueError(f"Duplicate or invalid runtimeName: {runtime}")
        else:
            runtime_names.add(runtime.casefold())
        entries.append(_decode(item, identifier, key, runtime, field, values.pop(key), section))
    if values:
        raise ValueError(f"Unknown INI keys: {list(values)}")
    if order is not None:
        numbers = {entry.key: entry.value for entry in entries}
        lower, upper = order
        if not numbers[lower] < numbers[upper]:
            raise ValueError(f"Expected {lower} < {upper}, got {numbers[lower]} and {numbers[upper]}")
    return entries


def validate_settings(schema: Path, ini: Path, *, content: bytes | None = None) -> dict:
    entries = read_settings(schema, ini, content=content)
    return dict(status="passed", settingsCount=len(entries), schemaPath=str(schema), iniPath=str(ini))


def _ini(path, content):
    values = {}
    sections = {"": values}
    for number, line in enumerate(content.decode("utf-8-sig").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.lstrip().startswith("["):
            header = re.fullmatch(r'\s*\[([^\[\]]+)\]\s*(?:#.*)?', line)
            if not header or (name := header[1].strip()) in sections:
                raise ValueError(f"Malformed or duplicate INI section at {path}:{number} ({line.strip()})")
            values = sections[name] = {}
            continue
        match = re.fullmatch(r'\s*([A-Za-z][A-Za-z0-9]*)\s*=\s*("(?:[^"\\]|\\["\\])*"|[^"#\s]+)\s*(?:#.*)?', line)
        if not match or match[1] in values:
            raise ValueError(f"Malformed or duplicate INI setting at {path}:{number} ({line.split('=', 1)[0].strip()})")
        values[match[1]] = match[2]
    return sections


def _decode(item, identifier, key, runtime, field, raw, section):
    kind, default = item["type"], item.get("default")
    storage = None
    minimum = maximum = None
    if kind == "number":
        storage = item.get("storage", "double")
        if (storage not in ("float", "double", "int32") or any(type(item[k]) not in (int, float)
                for k in ("default", "minimum", "maximum") if k in item)
                or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", raw)):
            raise ValueError(f"Invalid numeric setting: {key}")
        try:
            minimum = _double(str(item["minimum"])) if "minimum" in item else None
            maximum = _double(str(item["maximum"])) if "maximum" in item else None
            value = _double(raw)
            if default is not None:
                default = _double(str(default))
        except ValueError as error:
            raise ValueError(f"{key}: {error}") from error
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValueError(f"Invalid numeric range: {key}")
        if storage in ("float", "int32"):
            convert = _single if storage == "float" else _integer
            value = convert(value, key)
            if default is not None:
                default = convert(default, key)
        for label, number in (("fallback", default), ("INI", value)):
            if number is None:
                continue
            if (minimum is not None and number < minimum) or (maximum is not None and number > maximum):
                raise ValueError(f"Numeric {label} value outside range: {key} = {number}")
    elif {"minimum", "maximum", "storage"} & item.keys():
        raise ValueError(f"Numeric constraints on {key}")
    elif kind == "boolean" and ("default" not in item or isinstance(default, bool)) and raw.lower() in ("true", "false"):
        value = raw.lower() == "true"
    elif kind == "string" and raw.startswith('"') and (
            "default" not in item or isinstance(default, str) and not re.search(r"[\r\n]", default)):
        # _ini already restricts escapes to quote and backslash.
        value = json.loads(raw, strict=False)
    else:
        raise ValueError(f"Invalid {kind} setting: {key}")
    return Setting(identifier, key, runtime, field, kind, default, value, raw, storage, minimum, maximum, section)


def _integer(number: float, key: str) -> int:
    if not number.is_integer() or not -(2 ** 31) <= number < 2 ** 31:
        raise ValueError(f"Expected an int32 for {key}, got {number}")
    return int(number)


def _single(number: float, key: str) -> float:
    if abs(number) > 3.4028234663852886e38:
        raise ValueError(f"Float overflow: {key}")
    value, = struct.unpack("f", struct.pack("f", number))
    if value == 0 and number != 0:
        raise ValueError(f"Float underflow: {key}")
    return value
