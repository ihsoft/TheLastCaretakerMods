"""Publish only AssetNav's query operations as MCP tools."""

import json
import sqlite3
import sys

from . import queries, shared
from .operations import describe


OPERATIONS = describe()
NAMES = {op.replace("-", "_"): op for op in OPERATIONS}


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
    return [dict(name=name, description=OPERATIONS[op]["description"],
                 inputSchema=_schema(OPERATIONS[op]["parameters"]))
            for name, op in NAMES.items()]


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
