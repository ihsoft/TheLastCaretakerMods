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

    def check_inputs(self) -> None:
        for path in (self.schema, self.ini):
            _check_path(self.mod.parent, path)
            if not path.is_file():
                raise FileNotFoundError(path)
        schema = json.loads(self.schema.read_text(encoding="utf-8-sig"))
        if not isinstance(schema, dict) or schema.get("schemaVersion") != 2:
            raise ValueError(f"Expected a version 2 settings schema: {self.schema}")

    def validate(self, *, content: bytes | None = None) -> dict:
        self.check_inputs()
        schema = json.loads(self.schema.read_text(encoding="utf-8-sig"))
        if set(schema) == {"schemaVersion", "groups"}:
            groups = schema["groups"]
            if not isinstance(groups, list):
                raise ValueError("Expected settings groups")
            items = []
            for group in groups:
                if (not isinstance(group, dict) or set(group) - {"id", "settings", "comments"}
                        or not re.fullmatch(r"[a-zA-Z_-][a-zA-Z0-9_-]*", group.get("id", ""))
                        or not isinstance(group.get("settings"), list)):
                    raise ValueError(f"Invalid settings group: {group}")
                items.extend(group["settings"])
        elif set(schema) == {"schemaVersion", "settings"}:
            items = schema["settings"]
        else:
            raise ValueError(f"Invalid settings schema: {self.schema}")
        if not isinstance(items, list) or not items:
            raise ValueError("Expected a nonempty settings array")
        values = _ini(self.ini, self.ini.read_bytes() if content is None else content)
        ids, runtime_names = set(), set()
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
                raise ValueError(f"Missing or invalid setting: {key}")
            ids.add(identifier)
            if "::" in field:
                if "runtimeName" in item:
                    raise ValueError(f"External field with runtimeName: {key}")
            elif not re.fullmatch(pattern, runtime) or runtime.casefold() in runtime_names:
                raise ValueError(f"Duplicate or invalid runtimeName: {runtime}")
            else:
                runtime_names.add(runtime.casefold())
            _validate_value(item, key, values.pop(key))
        if values:
            raise ValueError(f"Unknown INI keys: {list(values)}")
        return dict(status="passed", settingsCount=len(items), schemaPath=str(self.schema), iniPath=str(self.ini))


def _ini(path, content):
    values = {}
    for number, line in enumerate(content.decode("utf-8-sig").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.fullmatch(r'\s*([A-Za-z][A-Za-z0-9]*)\s*=\s*("(?:[^"\\]|\\["\\])*"|[^"#\s]+)\s*(?:#.*)?', line)
        if not match or match[1] in values:
            raise ValueError(f"Malformed or duplicate INI setting at {path}:{number}")
        values[match[1]] = match[2]
    return values


def _validate_value(item, key, raw):
    kind, default = item["type"], item["default"]
    if kind != "number":
        if {"minimum", "maximum", "storage"} & item.keys():
            raise ValueError(f"Numeric constraints on {key}")
        if kind == "boolean" and isinstance(default, bool) and raw.lower() in ("true", "false"):
            return
        if kind == "string" and isinstance(default, str) and not re.search(r"[\r\n]", default) and raw.startswith('"'):
            return
        raise ValueError(f"Invalid {kind} setting: {key}")
    storage = item.get("storage", "double")
    if (storage not in ("float", "double") or any(type(item[k]) not in (int, float) or not math.isfinite(item[k])
            for k in ("default", "minimum", "maximum") if k in item)
            or not re.fullmatch(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", raw)):
        raise ValueError(f"Invalid numeric setting: {key}")
    for text in (str(default), raw):
        value = float(text)
        if storage == "float" and abs(value) <= 3.4028234663852886e38:
            value, = struct.unpack("f", struct.pack("f", value))
        elif storage == "float":
            raise ValueError(f"Float overflow: {key}")
        if (not math.isfinite(value) or value == 0 and re.search("[1-9]", text.lower().split("e")[0])
                or not item.get("minimum", -math.inf) <= value <= item.get("maximum", math.inf)):
            raise ValueError(f"Numeric value outside range: {key} = {text}")
