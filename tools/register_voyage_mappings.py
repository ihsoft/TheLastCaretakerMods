"""Publish a reviewed mapping candidate to the Voyage registry."""

import argparse
import json
import re
import shutil
import struct
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS.parent))
from tools.get_voyage_game_version import installed_version
from tools.voyage_tools.primary_profile import normalize
from tools.voyage_tools.native_defaults import validate as validate_defaults
from tools.voyage_tools.reflection import Mappings
from tools.voyage_tools.assets import mappings, validate_mapping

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
        raise ValueError("Expected an original new_voyage_mappings.py candidate.")

    return {
        "kind": candidate["kind"],
        "gameVersion": version,
        "gameVersionBasis": basis.strip(),
        "steamBuildId": build,
        "engineVersion": engine,
        "generator": candidate["dumper"],
        **{key: candidate[key] for key in ("attributeLimitations", "coverage") if key in candidate},
        "generatedAtUtc": candidate["generatedAtUtc"],
        "mappingFile": f"Voyage-{version}.usmap",
        "mappingLength": candidate["mappingLength"],
        "validation": {"mappingGate": "tools.voyage_tools.assets.validate_mapping"},
        "revalidateWhen": "Steam build ID changes",
    }


def _replace_entry(entry, stage, manifest):
    previous = json.loads((entry / MANIFEST).read_text(encoding="utf-8-sig"))
    identity = ("kind", "steamBuildId", "engineVersion", "gameVersion", "mappingFile")
    if any(previous.get(key) != manifest[key] for key in identity):
        raise ValueError(f"Replacement must match the registered build, engine and game version in {entry}")
    name = manifest["mappingFile"]
    target = entry / name
    # Both staged files have passed validation. Keep the old USMAP available
    # for rollback if the second replace fails (e.g. a locked manifest).
    backup = stage / "previous.usmap"
    shutil.copyfile(target, backup)
    (stage / name).replace(target)
    try:
        (stage / MANIFEST).replace(entry / MANIFEST)
    except OSError:
        backup.replace(target)
        raise


def register(candidate_dir, version=None, basis=None, *, replace_existing=False):
    candidate = json.loads((candidate_dir / MANIFEST).read_text(encoding="utf-8-sig"))
    fingerprint = json.loads((candidate_dir / "game-fingerprint.json").read_text(encoding="utf-8-sig"))
    build = str(candidate["steamBuildId"])
    if str(fingerprint["steam"]["buildId"]) != build or not build.isdecimal():
        raise ValueError("Candidate and captured Steam build differ")
    native_only = candidate["kind"] == "Voyage native defaults profile"
    if not native_only:
        capture = json.loads((candidate_dir / "primary-assets.json").read_text(encoding="utf-8-sig"))
        if capture["steamBuildId"] != build or capture["engineVersion"] != candidate["engineVersion"]:
            raise ValueError("Primary asset capture and mapping candidate versions differ")
    if native_only or candidate["kind"] == "Voyage primary asset profile":
        if replace_existing:
            raise ValueError("Replacement requires a full mapping candidate")
        if version is not None or basis is not None:
            raise ValueError("A profile update cannot change the game version")
        mapping = mappings(build, REGISTRY)
        path = mapping.with_name(MANIFEST)
        manifest = json.loads(path.read_text(encoding="utf-8-sig"))
        if candidate["engineVersion"] != manifest["engineVersion"]:
            raise ValueError("Profile and USMAP engine versions differ")
        key = "nativeDefaults" if native_only else "primaryAssets"
        schema = Mappings.read(mapping)
        profile = validate_defaults(candidate[key], schema) if native_only else normalize(capture, schema)
        if manifest.get(key) != profile:
            manifest[key] = profile
            with TemporaryDirectory(dir=REGISTRY.parent) as scratch:
                staged = Path(scratch) / MANIFEST
                staged.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8-sig")
                staged.replace(path)
        return path
    if version is None and basis is None:
        detected = installed_version(fingerprint["gameRoot"], expected_build=str(candidate["steamBuildId"]))
        version, basis = detected["gameVersion"], detected["gameVersionBasis"]
    elif version is None or basis is None:
        raise ValueError("Supply --game-version and --game-version-basis together.")
    manifest = registry_manifest(candidate, version, basis)
    entry = REGISTRY / f"steam-{build}-ue{manifest['engineVersion']}"
    if replace_existing and not entry.is_dir():
        raise FileNotFoundError(f"No existing registry entry to replace: {entry}")
    if not replace_existing and entry.exists():
        raise FileExistsError(f"Registry entry already exists: {entry}")

    # Stage outside the resolver's search tree on the same volume for atomic publication.
    with TemporaryDirectory(dir=REGISTRY.parent) as scratch:
        stage = Path(scratch) / "entry"
        stage.mkdir()
        mapping = stage / manifest["mappingFile"]
        shutil.copyfile(candidate_dir / candidate["mappingFile"], mapping)
        validate_mapping(mapping, manifest, build)
        schema = Mappings.read(mapping)
        manifest["primaryAssets"] = normalize(capture, schema)
        manifest["nativeDefaults"] = validate_defaults(candidate["nativeDefaults"], schema)
        (stage / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                                      encoding="utf-8-sig")
        if replace_existing:
            _replace_entry(entry, stage, manifest)
        else:
            stage.rename(entry)
    return entry / manifest["mappingFile"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-directory", required=True, type=Path)
    parser.add_argument("--replace-existing", action="store_true",
                        help="Replace a reviewed full entry for the same build, engine and game version.")
    parser.add_argument("--game-version", help="Explicit version confirmed for this candidate's build.")
    parser.add_argument("--game-version-basis", help="Source for the explicit version.")
    args = parser.parse_args()
    try:
        print(register(args.candidate_directory, args.game_version, args.game_version_basis,
                       replace_existing=args.replace_existing))
    except (OSError, ValueError, KeyError, TypeError, ImportError, RuntimeError,
            struct.error) as error:
        parser.exit(1, f"Mapping registration failed: {error}\n")


if __name__ == "__main__":
    main()
