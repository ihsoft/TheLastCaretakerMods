"""Run the engine's loose IoStore writer and verify its output with UnrealPak."""

import csv
from pathlib import Path
import re

from tools.UnrealEditorSupport.host import current_host

from . import package_store
from .native import run_tool


def _run(exe, log, *args):
    output = run_tool(log, exe, *args, "-unattended", "-nop4", "-NoCrashDialog",
                      "-LANGUAGE=en", f"-abslog={log / 'unreal.log'}", timeout=180)
    # UE 5.8 returns success for omitted packages and even for chunk hash mismatches.
    stderr = (log / "stderr.log").read_text(encoding="utf-8", errors="replace")
    for line in (output + "\n" + stderr).splitlines():
        if re.search(r": (?:Warning|Error|Fatal):|Read hash mismatch", line, re.I):
            raise ValueError(f"UnrealPak: {line.strip()} (see {log})")
    return output


def _check_reads(output, count, size):
    def number(pattern):
        match = re.search(pattern, output)
        return int(match[1].replace(",", "")) if match else None

    if (not re.search(r"Validation:\s+Enabled\b", output)
            or number(r"Dispatching ([\d,]+) chunk reads") != count
            or not re.search(r"Jobs Remaining: 0\b", output)
            or number(r"Display: ([\d,]+) bytes in ") != size):
        raise ValueError(f"Unconfirmed UnrealPak validation of {count} chunks ({size} bytes)")


def validate(exe: Path, container: Path, work: Path, expected: dict[str, str]):
    """Compare every header and bulk chunk with the selected stage, including its ID."""
    listing = work / "chunks.csv"
    _run(exe, work / "inventory", f"-ListContainer={container}", f"-Csv={listing}")
    chunks = {}
    count = size = headers = 0
    with listing.open(encoding="utf-8-sig", newline="") as stream:
        rows = csv.DictReader(stream, skipinitialspace=True)
        if not {"Filename", "ChunkType", "ChunkId", "Size"} <= set(rows.fieldnames or []):
            raise ValueError(f"Unexpected UnrealPak inventory format: {listing}")
        for row in rows:
            count += 1
            size += int(row["Size"])
            if row["ChunkType"] == "ContainerHeader":
                headers += 1
                continue
            path = row["Filename"].replace("\\", "/").removeprefix("../../../")
            if path in chunks or (row["ChunkType"] == "ExportBundleData") != path.endswith((".uasset", ".umap")):
                raise ValueError(f"Duplicate or mistyped IoStore chunk: {path}")
            chunks[path] = row["ChunkId"].lower()
    if headers != 1 or chunks != expected:
        changed = [p for p in expected.keys() | chunks.keys() if chunks.get(p) != expected.get(p)]
        raise ValueError(f"Unexpected IoStore inventory ({headers} headers): {sorted(changed)}. See {listing}")
    output = _run(exe, work / "validate", "IoStore", "-ProfileReadSpeed", "-ReadType=Read",
                  "-Validate", "-MaxJobCount=2", f"-Container={container}")
    _check_reads(output, count, size)
    return dict(chunks=count, bytesRead=size)


def encode(engine, game, stage, container, work, packages, additions, metadata, files):
    exe = current_host().unreal_pak(engine)
    work.mkdir(parents=True)
    manifest, expected = package_store.manifest(engine, work, metadata, packages, additions, files)
    scripts = (package_store.stock_script_objects(game, work) if additions
               else metadata / "scriptobjects.bin")
    if not scripts.stat().st_size:
        raise ValueError(f"Empty ScriptObjects: {scripts}")

    # The writer consumes .uexp alongside each header. Only the mod container ships.
    response = work / "response.txt"
    response.write_text("".join(f'"{(stage / p).as_posix()}" "../../../{p}" -compress\n'
                                for p in sorted(files)), encoding="utf-8")
    commands = work / "commands.txt"
    commands.write_text(f'-Output="{container.as_posix()}" -ContainerName="{container.stem}" '
                        f'-ResponseFile="{response.as_posix()}"\n', encoding="utf-8")
    # Match the UE 5.8 BaseGame.ini distribution profile, including block savings thresholds.
    _run(exe, work / "encode", "-blocksize=0", "-TargetPlatform=Windows",
         "-compressionformats=Oodle", "-compressmethod=Kraken", "-compresslevel=7",
         "-compressionMinBytesSaved=1024", "-compressionMinPercentSaved=5",
         f"-CreateGlobalContainer={work / 'global.utoc'}", f"-CookedDirectory={stage}",
         f"-PackageStoreManifest={manifest}", f"-ScriptObjects={scripts}", f"-Commands={commands}")
    result = validate(exe, container, work, expected)
    empty = work / "empty.txt"
    empty.write_bytes(b"")
    pak = container.with_suffix(".pak")
    _run(exe, work / "pak", pak, f"-Create={empty}")
    if not pak.stat().st_size:
        raise ValueError(f"Empty companion file: {pak}")
    return result
