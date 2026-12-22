"""Verify cooked containers and create candidates through the repository release tools."""

from dataclasses import dataclass, field
import json
from pathlib import Path

from .archive import Layout, publish_candidate
from .container import pack
from .build import BuildRun
from .game import BuildCheck, Game
from .installation import installation_target
from .paths import REPO, ToolPaths


@dataclass(frozen=True)
class Candidate:
    archive: Path
    manifest: Path
    evidence: Path
    dirty_source: bool
    localization: dict | None = field(default=None, compare=False)

    def summary(self) -> dict:
        result = dict(status="built", archivePath=str(self.archive), releaseManifestPath=str(self.manifest),
                      validationSummaryPath=str(self.evidence), dirtySource=self.dirty_source,
                      runtime="pending")
        if self.localization:
            result["localization"] = self.localization
        return result


def pack_stage(run: BuildRun, game: Game, packages: list[str], *,
               expected: dict[str, list[dict]], engine: Path) -> dict:
    validation, container = pack(run, game, packages, engine=engine, additions=packages)
    return dict(validation, **verify_stock(game, container, expected))


def verify_stock(game, container, expected):
    with game.open_assets(container) as reader:
        for package, objects in expected.items():
            if reader.load(package).objects != objects:
                raise ValueError(f"Packed properties differ from declared changes for {package}: {container}")
    return dict(verifiedOverrides=list(expected))


def package_release(
    run: BuildRun, game: Game, check: BuildCheck, changes: list[dict],
    *, producer: Path | None, allow_dirty_source: bool, validation: dict,
    layout: Layout | None = None,
) -> Candidate:
    name = run.mod.name
    layout = layout or Layout(name)
    current = Game.open(ToolPaths.load(), game_root=game.root)
    if current.steam_build_id != game.steam_build_id or check.actual != game.steam_build_id:
        raise ValueError(f"Release inputs no longer match Steam build {game.steam_build_id}")
    archive = run.output / f"{name}-{run.version}.zip"
    manifest = run.output / "release-manifest.json"
    sources = [run.mod, REPO / "tools/voyage_tools", REPO / "tools/runtime", REPO / "tools/coordination/locks.py"]
    if "taggedPackages" in validation:
        sources.extend(REPO / "tools" / item for item in (
            "coordination/unreal.py", "UnrealCookSupport", "UnrealEditorSupport", "BlueprintText"))
    if validation.get("importedBlueprints") or validation.get("importedDataAssets"):
        sources.append(REPO / "tools/UnrealStockBlueprint")
    if layout.plugin:
        sources.append(REPO / "tools/AssetPackaging")
    if producer is not None and not producer.is_relative_to(run.mod):
        sources.append(producer)
    installation_target(layout, current)
    dirty = publish_candidate(run, layout, sources, game.steam_build_id, allow_dirty_source)
    evidence = run.output / "build-evidence.json"
    report = dict(
        status="container-verified-runtime-pending",
        fingerprint=dict(capturedAtUtc=game.captured_at_utc.isoformat(), gameRoot=str(game.root),
                         steam=dict(appId="1783560", buildId=game.steam_build_id)),
        gameBuild=dict(pinnedSteamBuildId=check.pinned, actualSteamBuildId=check.actual,
                       ignoredPinnedGameVersion=check.ignored_mismatch),
        changes=changes, containerValidation=validation,
        archiveLayout=layout.kind,
        releaseValidation="archive-manifest-and-target",
    )
    evidence.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    localization = dict(validation.get("contentPlugin", {}).get("localization", {}))
    if "localize" in validation:
        localization["Localize"] = validation["localize"]
    return Candidate(archive, manifest, evidence, dirty, localization or None)
