"""Optional independent live verification only. Never imported by the offline producer."""

from datetime import UTC, datetime
import os
from pathlib import Path
import re
import subprocess
import time

from tools.processes import process_api, running_processes
from .assets import mappings, validate_mapping
from .game import Game
from .mapping_capture import ENGINE, fingerprint, install_gui
from .native import read, write
from .primary_profile import normalize
from .reflection import Mappings

SHIPPING = "VoyageSteam-Win64-Shipping.exe"


def deployed_files(root):
    project = root / "Voyage"
    paks = project / "Content/Paks"
    stock = re.compile(r"(global|pakchunk\d+(optional)?-Windows)(\.pak|\.utoc|(?:_s\d+)?\.ucas)", re.I)

    def fail(error):
        raise error

    for folder, _, files in os.walk(paks, onerror=fail):
        for name in files:
            if (Path(name).suffix.lower() in {".pak", ".ucas", ".utoc"}
                    and (Path(folder) != paks or not stock.fullmatch(name))):
                yield Path(folder) / name
    mods = project / "Mods"
    if mods.is_dir():
        for folder, _, files in os.walk(mods, onerror=fail):
            for name in files:
                if name.lower().endswith(".uplugin"):
                    yield Path(folder) / name
    for proxy in ("version.dll", "dwmapi.dll", "xinput1_3.dll", "dinput8.dll", "UE4SS.dll", "ue4ss/UE4SS.dll"):
        path = project / "Binaries/Win64" / proxy
        if path.is_file():
            yield path


def stock_process(game):
    files = list(deployed_files(game.root))
    if files:
        raise ValueError("Restart Voyage without deployed mods:\n" + "\n".join(map(str, files)))
    matches = running_processes(SHIPPING)
    if len(matches) != 1:
        raise ValueError(f"Expected one running {SHIPPING}, found {len(matches)}")
    api = process_api()
    try:
        proc = api.Process(matches[0]["pid"])
        exe = Path(proc.exe()).resolve()
    except api.Error as error:
        raise RuntimeError(f"Cannot inspect Voyage process: {error}") from error
    if exe != (game.root / "Voyage/Binaries/Win64" / SHIPPING).resolve():
        raise ValueError("Voyage process belongs to another installation")
    return proc


def check_session(game, proc):
    if (not proc.is_running() or Game.open(game_root=game.root).steam_build_id != game.steam_build_id
            or stock_process(game) != proc):
        raise ValueError("Stock session changed during capture")


def run_native(command, folder, stdout, stderr, timeout, concurrency):
    with (folder / stdout).open("xb") as out, (folder / stderr).open("xb") as err:
        try:
            subprocess.run(list(map(str, command)), stdout=out, stderr=err, check=True,
                           env=dict(os.environ, JMAP_CONCURRENCY=str(concurrency)), timeout=timeout)
        except subprocess.SubprocessError as error:
            raise RuntimeError(f"{error}. See {folder / stderr}") from error


def capture(game, dumper, output, *, primary_only=False, install=False, concurrency=128,
            minimum_age=60, samples=3, interval=3, timeout=180, dump_timeout=600):
    if primary_only and install:
        raise ValueError("Profile-only capture cannot install a USMAP")
    build = game.steam_build_id
    reviewed = mappings(build) if primary_only else None
    proc = stock_process(game)
    reader = dumper.with_name("voyage_primary_assets.exe")
    if not reader.is_file() or (not primary_only and not dumper.is_file()):
        raise FileNotFoundError("Missing jmap pair. Run tools/build_jmap.py")
    if subprocess.check_output([reader, "--version"], timeout=15, text=True).strip() != "voyage_primary_assets 2":
        raise ValueError("Rebuild the jmap pair with tools/build_jmap.py")
    warmup = max(0, proc.create_time() + minimum_age - time.time())
    if warmup >= timeout:
        raise ValueError("Minimum process age exceeds the readiness deadline")
    if warmup:
        time.sleep(warmup)
    check_session(game, proc)
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    folder = output.resolve() / f"steam-{build}-jmap-{timestamp}"
    folder.mkdir(parents=True)
    write(folder / "game-fingerprint.json", fingerprint(game))
    remaining = max(1, int(timeout - warmup))
    run_native([reader, proc.pid, build, ENGINE, samples, interval, remaining], folder,
               "primary-assets.json", "primary-assets.stderr.log", remaining + dump_timeout, concurrency)
    check_session(game, proc)
    profile = read(folder / "primary-assets.json")
    evidence = profile["reflection"]
    if (profile["steamBuildId"] != build or profile["engineVersion"] != ENGINE
            or evidence["stableSampleCount"] < samples or not 10000 <= evidence["numElements"] < 5000000):
        raise ValueError(f"Invalid reflection capture in {folder}")
    write(folder / "reflection-scan.json", dict(
        kind="Voyage reflection readiness evidence", processId=proc.pid,
        processStartedAtUtc=datetime.fromtimestamp(proc.create_time(), UTC).isoformat(),
        minimumProcessAgeSeconds=minimum_age, stableSampleCount=samples, candidate=evidence,
        capturedAtUtc=datetime.now(UTC).isoformat()))
    manifest = folder / "mapping-manifest.json"
    if primary_only:
        normalize(profile, Mappings.read(reviewed))
        write(manifest, dict(kind="Voyage primary asset profile", steamBuildId=build, engineVersion=ENGINE))
        return dict(candidateDirectory=str(folder), steamBuildId=build)

    mapping = folder / "Mappings.usmap"
    run_native([dumper, "--pid", proc.pid, "--engine-version", ENGINE, "--all", mapping],
               folder, "jmap.stdout.log", "jmap.stderr.log", dump_timeout, concurrency)
    check_session(game, proc)
    meta = dict(kind="Voyage reflection mappings", steamBuildId=build, engineVersion=ENGINE,
                dumper="ihsoft/jmap Voyage UE 5.8 compatibility fork", resolver="jmap patternsleuth",
                liveProcessId=proc.pid, reflectionScan="reflection-scan.json", concurrency=concurrency,
                mappingFile=mapping.name, mappingLength=mapping.stat().st_size,
                stdoutLog="jmap.stdout.log", stderrLog="jmap.stderr.log",
                generatedAtUtc=datetime.now(UTC).isoformat())
    validate_mapping(mapping, meta, build)
    reflection = Mappings.read(mapping)
    if not reflection.schemas or not reflection.enum_definitions or any(
            s.package is None or s.flags is None for rows in (reflection.schemas, reflection.enum_definitions)
            for s in rows):
        raise ValueError(f"Missing PPTH/EATR. Rebuild both tools. Candidate: {folder}")
    normalize(profile, reflection)
    write(manifest, meta)
    gui = install_gui(mapping, build, timestamp) if install else None
    return dict(result="success", candidateDirectory=str(folder), gameProcessId=proc.pid,
                mappingsPath=str(mapping), manifestPath=str(manifest), length=meta["mappingLength"],
                steamBuildId=build, uassetGuiPath=gui)
