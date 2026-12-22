"""Opt-in UAssetGUI diagnostics, independent of mapping generation and mod builds."""

from datetime import UTC, datetime
import json
import os
from pathlib import Path
import tempfile

from tools.runtime.commands import run_tool
from tools.voyage_tools.assets import validate_mapping
from tools.voyage_tools.native import BIN, read, write
from tools.voyage_tools.paths import REPO


def _windows():
    if os.name != "nt":
        raise RuntimeError("UAssetGUI requires Windows x64 with .NET 10 Desktop")


def install_mapping(mapping: Path):
    _windows()
    meta = read(mapping.with_name("mapping-manifest.json"))
    build = validate_mapping(mapping, meta)["steamBuildId"]
    if not build.isdecimal() or mapping.name != meta.get("mappingFile"):
        raise ValueError("Expected the USMAP named by its adjacent Voyage manifest")
    if not os.environ.get("LOCALAPPDATA"):
        raise RuntimeError("UAssetGUI needs a Windows profile with LOCALAPPDATA")
    folder = Path(os.environ["LOCALAPPDATA"]) / "UAssetGUI/Mappings"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"Voyage-{build}.usmap"
    data = mapping.read_bytes()
    if target.exists():
        old = target.read_bytes()
        if old == data:
            return str(target)
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
        with (folder / f"Voyage-{build}.backup-{stamp}.usmap").open("xb") as backup:
            backup.write(old)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        staged = Path(tmp) / target.name
        staged.write_bytes(data)
        staged.replace(target)
    return str(target)


def _document(path):
    data = read(path)
    if not data.get("Exports") or any("RawExport" in e["$type"] for e in data["Exports"]):
        raise ValueError(f"Missing or raw exports: {path}")
    if "SpecifiedEngineVersion" in data:
        raise ValueError(f"Runtime engine hint leaked into JSON: {path}")
    return data


def _assignment(data):
    functions = [e for e in data["Exports"] if e.get("ObjectName") == "GenerateAndSetLocation"]
    if len(functions) != 1:
        raise ValueError("Expected exactly one GenerateAndSetLocation function")
    calls = [e for e in functions[0]["ScriptBytecode"]
             if "EX_LetBool" in e["$type"] and "CanPlace" in json.dumps(e)]
    if len(calls) != 1:
        raise ValueError("Expected exactly one CanPlace assignment")
    return calls[0]


def _payload(path):
    exports = path.with_suffix(".uexp")
    return path.read_bytes(), exports.read_bytes() if exports.exists() else None


def roundtrip(asset: Path, mapping: Path, *, gui=BIN / "UAssetGUI.exe", engine="5.8", can_place=False):
    _windows()
    gui, asset, mapping = (p.resolve(strict=True) for p in (gui, asset, mapping))
    root = REPO / "Tmp/tests"
    root.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="gui-json-", dir=root))

    def invoke(step, *args):
        run_tool(run / step, gui, "--portable", *args, timeout=45)

    original = run / "original.json"
    before = _payload(asset)
    invoke("read", "tojson", asset, original, engine, mapping)
    expected = _document(original)
    results = []
    modes = ["unchanged", "obsolete-hint"]
    if can_place:
        modes.append("changed")
    for mode in modes:
        data = read(original)
        if mode == "obsolete-hint":
            data["SpecifiedEngineVersion"] = "VER_UE5_7" if engine == "5.8" else "VER_UE5_8"
        if mode == "changed":
            _assignment(data)["AssignmentExpression"] = {
                "$type": "UAssetAPI.Kismet.Bytecode.Expressions.EX_True, UAssetAPI"}
        document = run / (mode + ".json")
        output = run / (mode + ".uasset")
        reopened = run / (mode + "-reopened.json")
        write(document, data)
        invoke(mode + "-write", "fromjson", document, output, mapping, engine)
        invoke(mode + "-read", "tojson", output, reopened, engine, mapping)
        actual = _document(reopened)
        for field in ("ObjectVersion", "ObjectVersionUE5", "CustomVersionContainer"):
            if expected[field] != actual[field]:
                raise ValueError(f"{mode} changed {field}: {reopened}")
        payload = _payload(output)
        if mode == "changed":
            if "EX_True," not in _assignment(actual)["AssignmentExpression"]["$type"]:
                raise ValueError(f"CanPlace edit did not survive reopening: {output}")
        elif before[1] != payload[1]:
            raise ValueError(f"{mode} changed the export payload: {output}")
        results.append(dict(mode=mode, byteIdentical=before == payload, rawExports=0, output=str(output)))
    if before != _payload(asset):
        raise ValueError(f"Source changed during the test: {asset}")
    report = dict(status="passed", engineVersion=engine, cases=results, guiPath=str(gui),
                  mappingPath=str(mapping), reportPath=str(run / "summary.json"))
    write(run / "summary.json", report)
    return report
