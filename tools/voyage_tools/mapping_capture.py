"""Generate stock Voyage mappings and class defaults entirely offline."""

from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from .assets import mappings, validate_mapping
from .game import Game
from .mapping_attributes import LIMITS
from .native import read, write
from .native_defaults import validate as validate_defaults
from .primary_profile import normalize
from .reflection import Mappings

ENGINE = "5.8"


def fingerprint(game):
    return dict(capturedAtUtc=game.captured_at_utc.isoformat(), gameRoot=str(game.root),
                steam=dict(appId="1783560", buildId=game.steam_build_id))


def resolve(game):
    path = mappings(game.steam_build_id)
    manifest = path.with_name("mapping-manifest.json")
    meta = read(manifest)
    return dict(mappingsPath=str(path), manifestPath=str(manifest), length=path.stat().st_size,
                steamBuildId=game.steam_build_id, engineVersion=meta["engineVersion"])


def _check_types(result):
    missing = Counter()

    def check(t):
        if t.kind == "Struct" and t.name not in result.types:
            raise ValueError(f"Unresolved struct reference {t.name}")
        if t.kind == "Enum" and t.name not in result.enums:
            missing[t.name] += 1
        for arg in t.arguments:
            check(arg)

    for s in result.schemas:
        if s.parent and s.parent not in result.types:
            raise ValueError(f"Unknown parent {s.parent} in {s.package}.{s.name}")
        for prop in s.properties:
            check(prop.type)
    return dict(missing)


def _generate(game, folder, reviewed, *, native_only, key_folder):
    from .mapping_exe import Image, extract, open_executable
    from .mapping_defaults import read_defaults, read_native_defaults
    from .mapping_settings import read_settings
    from .mapping_cooked import collect
    from .usmap_writer import serialize

    settings = None if native_only else read_settings(game, key_folder=key_folder)
    pe, decoder = open_executable(game)
    with pe:
        image = Image(pe, decoder)
        native, attrs, classes = extract(image)
        if native_only or not reviewed:
            defaults = read_native_defaults(image, native, classes)
            if native_only:
                return {}, validate_defaults(defaults, Mappings.read(reviewed))
        profile = dict(steamBuildId=game.steam_build_id, engineVersion=ENGINE,
                       source="Stock Game.ini and static native FName initializers",
                       settings=settings, defaults=read_defaults(image, native, classes))
    del image, classes
    normalize(profile, native)
    write(folder / "primary-assets.json", profile)
    if reviewed:
        normalize(profile, Mappings.read(reviewed))
        return {}, None
    with TemporaryDirectory(dir=folder) as scratch:
        seed = Path(scratch) / "native.usmap"
        seed.write_bytes(serialize(native))
        result, summary, headers = collect(game, seed, native, attrs, ENGINE)
    summary.update(nativeSchemas=len(native.schemas), nativeEnums=len(native.enum_definitions),
                   schemas=len(result.schemas), enums=len(result.enum_definitions),
                   unresolvedEnumReferences=_check_types(result),
                   fields=sum(len(s.properties) for s in result.schemas))
    path = folder / "Mappings.usmap"
    path.write_bytes(serialize(result))
    parsed = Mappings.read(path)
    if parsed.enum_definitions != result.enum_definitions or len(parsed.schemas) != len(result.schemas):
        raise ValueError("Incomplete mapping round trip")
    for a, b in zip(parsed.schemas, result.schemas):
        if (a.name, a.package, a.flags, a.kind, a.slots, a.parent, tuple(a.properties)) != (
                b.name, b.package, b.flags, b.kind, b.slots, b.parent, tuple(b.properties)):
            raise ValueError(f"Schema round trip failed for {b.package}.{b.name}")
    summary["headers"] = headers.verify(parsed)
    normalize(profile, parsed)
    return summary, validate_defaults(defaults, parsed)


def capture(game, output, *, primary_only=False, native_only=False, key_folder="Latest"):
    """Build a candidate from a single installation. Write the manifest last."""
    build = game.steam_build_id
    if primary_only and native_only:
        raise ValueError("Choose one profile update or generate full mappings")
    reviewed = mappings(build) if primary_only or native_only else None
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    folder = output.resolve() / f"steam-{build}-offline-{timestamp}"
    folder.mkdir(parents=True)
    write(folder / "game-fingerprint.json", fingerprint(game))
    try:
        generated = _generate(game, folder, reviewed, native_only=native_only, key_folder=key_folder)
    except Exception as error:
        raise RuntimeError(f"Offline extraction failed in {folder}: {error}") from error
    if Game.open(game_root=game.root).steam_build_id != build:
        raise ValueError(f"Steam build changed during extraction in {folder}")
    summary, defaults = generated
    manifest = folder / "mapping-manifest.json"
    meta = dict(steamBuildId=build, engineVersion=ENGINE, generatedAtUtc=datetime.now(UTC).isoformat(),
                dumper="Voyage Python offline UE 5.8 (EXE, CUE4Parse IoStore and Game.ini)")
    response = dict(result="success", candidateDirectory=str(folder), manifestPath=str(manifest),
                    steamBuildId=build)
    if primary_only:
        write(manifest, dict(meta, kind="Voyage primary asset profile"))
        return response
    meta["nativeDefaults"] = defaults
    if native_only:
        write(manifest, dict(meta, kind="Voyage native defaults profile"))
        return response

    path = folder / "Mappings.usmap"
    meta.update(kind="Voyage reflection mappings", mappingFile=path.name, mappingLength=path.stat().st_size,
                coverage=summary, attributeLimitations=LIMITS)
    validate_mapping(path, meta, build)
    write(manifest, meta)
    return dict(response, mappingsPath=str(path), length=meta["mappingLength"],
                coverage=summary)
