"""Flat schema-backed settings for a maintained mod project."""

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
    default: bool | float | str
    value: bool | float | str
    raw: str
    storage: str | None
    minimum: float | None
    maximum: float | None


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
    """Read and validate a complete flat INI. Builds pass the exact bytes they will ship."""
    items = _declarations(_schema(schema))
    if not isinstance(items, list) or not items:
        raise ValueError("Expected a nonempty settings array")
    values = _ini(ini, ini.read_bytes() if content is None else content)
    ids, runtime_names = set(), set()
    entries = []
    for item in items:
        if (not isinstance(item, dict) or not {"type", "default"} <= item.keys()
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
        entries.append(_decode(item, identifier, key, runtime, field, values.pop(key)))
    if values:
        raise ValueError(f"Unknown INI keys: {list(values)}")
    return tuple(entries)


def validate_settings(schema: Path, ini: Path, *, content: bytes | None = None) -> dict:
    entries = read_settings(schema, ini, content=content)
    return dict(status="passed", settingsCount=len(entries), schemaPath=str(schema), iniPath=str(ini))


def _ini(path, content):
    values = {}
    for number, line in enumerate(content.decode("utf-8-sig").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r'\s*([A-Za-z][A-Za-z0-9]*)\s*=\s*("(?:[^"\\]|\\["\\])*"|[^"#\s]+)\s*(?:#.*)?', line)
        if not match or match[1] in values:
            raise ValueError(f"Malformed or duplicate INI setting at {path}:{number} ({line.split('=', 1)[0].strip()})")
        values[match[1]] = match[2]
    return values


def _decode(item, identifier, key, runtime, field, raw):
    kind, default = item["type"], item["default"]
    storage = None
    minimum = maximum = None
    if kind == "number":
        storage = item.get("storage", "double")
        if (storage not in ("float", "double") or any(type(item[k]) not in (int, float)
                for k in ("default", "minimum", "maximum") if k in item)
                or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", raw)):
            raise ValueError(f"Invalid numeric setting: {key}")
        try:
            minimum = _double(str(item["minimum"])) if "minimum" in item else None
            maximum = _double(str(item["maximum"])) if "maximum" in item else None
            default, value = _double(str(default)), _double(raw)
        except ValueError as error:
            raise ValueError(f"{key}: {error}") from error
        if minimum is not None and maximum is not None and minimum > maximum:
            raise ValueError(f"Invalid numeric range: {key}")
        if storage == "float":
            default, value = _single(default, key), _single(value, key)
        for label, number in (("fallback", default), ("INI", value)):
            if (minimum is not None and number < minimum) or (maximum is not None and number > maximum):
                raise ValueError(f"Numeric {label} value outside range: {key} = {number}")
    elif {"minimum", "maximum", "storage"} & item.keys():
        raise ValueError(f"Numeric constraints on {key}")
    elif kind == "boolean" and isinstance(default, bool) and raw.lower() in ("true", "false"):
        value = raw.lower() == "true"
    elif kind == "string" and isinstance(default, str) and not re.search(r"[\r\n]", default) and raw.startswith('"'):
        # _ini already restricts escapes to quote and backslash.
        value = json.loads(raw, strict=False)
    else:
        raise ValueError(f"Invalid {kind} setting: {key}")
    return Setting(identifier, key, runtime, field, kind, default, value, raw, storage, minimum, maximum)


def _single(number: float, key: str) -> float:
    if abs(number) > 3.4028234663852886e38:
        raise ValueError(f"Float overflow: {key}")
    value, = struct.unpack("f", struct.pack("f", number))
    if value == 0 and number != 0:
        raise ValueError(f"Float underflow: {key}")
    return value
