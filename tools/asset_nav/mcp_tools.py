"""Publish only AssetNav's query operations as MCP tools."""

import json
import sqlite3
import sys

from . import queries, shared
from .operations import describe


OPERATIONS = describe()
NAMES = {op.replace("-", "_"): op for op in OPERATIONS}

# Keep MCP names out of the CLI and Python operation descriptions.
_HINTS = {
    "projects": "Use `project_diff` to check which paths appear in a cooked snapshot.",
    "mods": "Use `mod_users` for possible consumers across cooked builds.",
    "compare": "Check `schema_diff` for layout changes even when package data matches.",
    "schema_diff": "Use `compare` for cooked read errors and mod overrides.",
    "users": "Check `project_users` for saved sources and `mod_users` for cooked mods.",
    "refs": "Use `evidence` to identify the export and field behind a link.",
    "path": "Check each hop with `evidence` and instance overrides with `get`.",
    "get": "If the value changes in game, check `field_usage` on the owning class.",
    "access": "Check instance overrides on the owning widget with `get`.",
    "logic": "Use `flow` for branch conditions and `effects` for indirect changes.",
    "callers": "Use `arguments` to compare inputs from different Blueprint callers.",
    "arguments": "Trace the value reaching a use with `origins`.",
    "reads": "Use `field_usage` to separate owners or `native_field` for native reads.",
    "writes": "Try `field_usage` for callers of native writers, `native_field` for stores and `effects` for indirect Blueprint changes.",
    "bindings": "Check `native_sites` for native subscriptions even if Blueprint results are empty.",
    "fields": "Use `field_usage` for code accesses and `get` for stored values.",
    "field_usage": "Use `get` for instance overrides and `effects` for indirect Blueprint changes.",
    "method": "Use `native` for one owner's code and `native_sites` for callback registrations.",
    "native": "Use `native_field` to find other methods accessing a field.",
    "native_field": "Use `field_usage` for Blueprint uses and `native` for method context.",
    "native_sites": "Use `native` for the enclosing method and `bindings` for Blueprint subscriptions.",
}


def _schema(fields):
    properties = {}
    for key, field in fields.items():
        item = dict(type=field["type"])
        if "choices" in field:
            item["enum"] = field["choices"]
        if "minimum" in field:
            item["minimum"] = field["minimum"]
        if field.get("repeatable"):
            item["minLength"] = 1
            item = dict(anyOf=[item, dict(type="array", minItems=1, items=item)])
        elif field["required"] and field["type"] == "string":
            item["minLength"] = 1
        if "default" in field:
            item["default"] = field["default"]
        help_text = field.get("help", "")
        group = field.get("exclusiveGroup")
        if group:
            peers = [k for k, f in fields.items() if k != key and f.get("exclusiveGroup") == group]
            if peers:
                help_text = f"{help_text}. Incompatible with {', '.join(peers)}."
        if help_text:
            item["description"] = help_text
        properties[key] = item
    return dict(type="object", properties=properties, additionalProperties=False,
                required=[key for key, field in fields.items() if field["required"]])


def tools():
    result = []
    for name, op in NAMES.items():
        description = OPERATIONS[op]["description"]
        if name in _HINTS:
            description += ". " + _HINTS[name]
        result.append(dict(name=name, description=description, inputSchema=_schema(OPERATIONS[op]["parameters"])))
    return result


def call(name, arguments, progress):
    """Keep the tool name authoritative even for clients that skip schema validation."""
    try:
        if "op" in arguments:
            raise ValueError("Use the tool name to select the query")
        request = dict(arguments, op=NAMES[name])
        try:
            result = shared.execute(request, progress=progress)
        except shared.NotConnected as error:
            notice = f"AssetNav: {error}. Running directly."
            print(notice, file=sys.stderr, flush=True)
            progress(notice)
            result = queries.execute(request, progress=progress)
        text = json.dumps(result, allow_nan=False, separators=(",", ":"))
        return dict(content=[dict(type="text", text=text)], structuredContent=result)
    except (ValueError, OSError, RuntimeError, sqlite3.Error) as error:
        return dict(isError=True, content=[dict(type="text", text=str(error))])
