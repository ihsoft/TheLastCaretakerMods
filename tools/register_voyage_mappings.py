"""Publish a reviewed mapping candidate to the Voyage registry."""

import argparse
import json
import re
import shutil
import struct
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from run_powershell import run_windows_powershell
from get_voyage_game_version import installed_version


TOOLS = Path(__file__).resolve().parent
REGISTRY = TOOLS.parent / "mappings" / "Voyage"
MANIFEST = "mapping-manifest.json"


def registry_manifest(candidate, version, basis):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", version) or not basis.strip():
        raise ValueError("Supply a dotted game version and its source.")
    build = str(candidate["steamBuildId"])
    engine = candidate["engineVersion"]
    if not re.fullmatch(r"[0-9]+", build) or not re.fullmatch(r"[0-9]+\.[0-9]+(?:\.[0-9]+)?", engine):
        raise ValueError("Expected a numeric Steam build ID and a dotted engine version.")
    if candidate["kind"] != "Voyage reflection mappings" or candidate["mappingFile"] != "Mappings.usmap":
        raise ValueError("Expected an original New-VoyageMappings candidate.")

    major, minor = engine.split(".")[:2]
    return {
        "kind": candidate["kind"],
        "gameVersion": version,
        "gameVersionBasis": basis.strip(),
        "steamBuildId": build,
        "engineVersion": engine,
        "uassetApiEngineVersion": f"VER_UE{major}_{minor}",
        "generator": candidate["dumper"],
        "generatedAtUtc": candidate["generatedAtUtc"],
        "mappingFile": f"Voyage-{version}.usmap",
        "mappingLength": candidate["mappingLength"],
        "validation": {"mappingGate": "Test-VoyageMappings.ps1"},
        "revalidateWhen": "Steam build ID changes",
    }


def register(candidate_dir, version=None, basis=None):
    candidate = json.loads((candidate_dir / MANIFEST).read_text(encoding="utf-8-sig"))
    if version is None and basis is None:
        fingerprint = json.loads((candidate_dir / "game-fingerprint.json").read_text(encoding="utf-8-sig"))
        detected = installed_version(fingerprint["gameRoot"], expected_build=str(candidate["steamBuildId"]))
        version, basis = detected["gameVersion"], detected["gameVersionBasis"]
    elif version is None or basis is None:
        raise ValueError("Supply --game-version and --game-version-basis together.")
    manifest = registry_manifest(candidate, version, basis)
    build = manifest["steamBuildId"]
    entry = REGISTRY / f"steam-{build}-ue{manifest['engineVersion']}"
    if entry.exists():
        raise FileExistsError(f"Registry entry already exists: {entry}")

    # Stage outside the resolver's search tree on the same volume for atomic publication.
    with TemporaryDirectory(dir=REGISTRY.parent) as scratch:
        stage = Path(scratch) / "entry"
        stage.mkdir()
        mapping = stage / manifest["mappingFile"]
        shutil.copyfile(candidate_dir / candidate["mappingFile"], mapping)
        (stage / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8-sig")
        status = run_windows_powershell([
            "-File", str(TOOLS / "Test-VoyageMappings.ps1"), "-MappingsPath", str(mapping),
            "-ManifestPath", str(stage / MANIFEST), "-ExpectedSteamBuildId", build,
        ])
        if status:
            raise ValueError(f"Mapping validation failed (exit {status}).")
        stage.rename(entry)
    return entry / manifest["mappingFile"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-directory", required=True, type=Path)
    parser.add_argument("--game-version", help="Explicit version confirmed for this candidate's build.")
    parser.add_argument("--game-version-basis", help="Source for the explicit version.")
    args = parser.parse_args()
    try:
        print(register(args.candidate_directory, args.game_version, args.game_version_basis))
    except (OSError, ValueError, KeyError, TypeError, ImportError, RuntimeError,
            subprocess.SubprocessError, struct.error) as error:
        parser.exit(1, f"Mapping registration failed: {error}\n")


if __name__ == "__main__":
    main()
