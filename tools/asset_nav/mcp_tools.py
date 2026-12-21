"""Publish only AssetNav's query operations as MCP tools."""

import json
import sqlite3
import sys

from . import queries, shared
from .operations import describe


OPERATIONS = describe()
NAMES = {op.replace("-", "_"): op for op in OPERATIONS}

# These queries can include nested traces or several independently paged groups.
# Keep the same evidence per row and allow an explicit limit on every call.
_SHORT_PAGES = {"bindings", "callers", "reads", "writes", "arguments", "effects",
                "field_usage", "function_usage", "event_usage"}
_PAGE_SIZE = 5

# Keep MCP names out of the CLI and Python operation descriptions.
_HINTS = {
    "projects": "Use `project_diff` to check which paths appear in a cooked snapshot.",
    "mods": "Use `paks` for file conflicts, `registry` for primary ID conflicts and `mod_users` for consumers.",
    "paks": "Use all_mods for registered mods. Check gaps. Shared paths do not establish load order. Use `pak_search` for content and `registry` for asset IDs.",
    "pak_search": "Use namespace and key to follow translations across cultures. Check gaps and use `paks` for file collisions. Static entries do not establish runtime precedence.",
    "find": "Use `paks` for mounted files and `registry` to check registrations and primary asset IDs.",
    "search": "Use `pak_search` for INI, JSON, plugin settings and translated text.",
    "registry": "Select mod or all_mods. Compare the registry owner (mod) with packageProviders. Check gaps. "
                "Use `users` for package consumers and `pak_search` for scan settings. Verify discovery in game.",
    "compare": "Check `schema_diff` for layout changes even when package data matches.",
    "schema_diff": "Use `compare` for cooked read errors and mod overrides.",
    "users": "Check `project_users` for saved sources and `mod_users` for cooked mods.",
    "refs": "Use `evidence` to identify the export and field behind a link.",
    "path": "Check each hop with `evidence` and instance overrides with `get`.",
    "get": "If the value changes in game, check `field_usage` on the owning class.",
    "access": "Check instance overrides on the owning widget with `get`.",
    "logic": "Use `flow` for branch conditions and `effects` for indirect changes.",
    "calls": "Before reusing a callee, check its owner, flags and direct effects with `function_usage`.",
    "callers": "Use `function_usage` to separate owners and `arguments` to compare Blueprint inputs.",
    "arguments": "Trace the value reaching a use with `origins`.",
    "reads": "Use `field_usage` to separate owners or `native_field` for native reads.",
    "writes": "Try `field_usage` for callers of native writers, `native_field` for stores and `effects` for indirect Blueprint changes.",
    "bindings": "With the event owner, use `event_usage`. For a callback name, check `native_sites` even if Blueprint results are empty.",
    "fields": "Use `event_usage` for multicast delegates, `field_usage` for code accesses and `get` for stored values.",
    "event_usage": "Include project or mod for its sites first. Check handlers with `function_usage`. Verify active subscriptions in game.",
    "field_usage": "If a value reverts, check a writer with `function_usage` before calling it. Use `get` for instance overrides.",
    "function_usage": "Check `effects` for indirect Blueprint changes, `native_sites` for registrations and `access` for widget receivers. Verify in game.",
    "method": "Use `function_usage` for one owner's callers and `native_sites` for callback registrations.",
    "methods": "Check `function_usage` before calling a candidate from a mod. Include project or mod to find its own calls.",
    "native": "Use `function_usage` for direct callers and `native_field` for other methods accessing a field.",
    "native_field": "Use `field_usage` for Blueprint uses and `native` for method context.",
    "native_sites": "Use `event_usage` with the event owner to include Blueprint subscriptions, or `native` for the enclosing method.",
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
        schema = _schema(OPERATIONS[op]["parameters"])
        if name in _SHORT_PAGES:
            schema["properties"]["limit"].update(
                default=_PAGE_SIZE, description="Rows per group. Increase when truncated. "
                "Selected project or mod sites come first in cross-package lookups.")
        result.append(dict(name=name, description=description, inputSchema=schema))
    return result


def call(name, arguments, progress):
    """Keep the tool name authoritative even for clients that skip schema validation."""
    try:
        if "op" in arguments:
            raise ValueError("Use the tool name to select the query")
        request = dict(arguments, op=NAMES[name])
        if name in _SHORT_PAGES:
            request.setdefault("limit", _PAGE_SIZE)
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
