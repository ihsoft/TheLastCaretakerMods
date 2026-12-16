"""Build stock overrides and relocations without an Unreal project."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
import json
from pathlib import Path

from .assets import StockAsset, extract_stock, stock_path, virtual_path
from .archive import Layout
from .build import BuildOptions, BuildRun
from .game import BuildCheck, Game
from .properties import AssetOverride
from .relocation import PackageCopy, Relocation
from .release import Candidate, pack_stage, package_release
from .installation import InstallOptions, ValidatedRelease
from .settings import ini_source, stage_ini
from .toolchain import require_build_tools


@dataclass
class StockBuild:
    _run: BuildRun
    _check: BuildCheck
    _game: Game
    _options: BuildOptions
    assets: dict[str, StockAsset]
    _changes: list[dict] = field(default_factory=list, init=False)
    _expected: dict[str, list[dict]] = field(default_factory=dict, init=False)
    _script_objects: bool = field(default=False, init=False)

    @classmethod
    @contextmanager
    def open(
        cls, mod_name: str, packages: Iterable[str], options: BuildOptions = BuildOptions(),
    ) -> Iterator["StockBuild"]:
        if not mod_name or Path(mod_name).name != mod_name or mod_name == "..":
            raise ValueError(f"Expected a mod name: {mod_name}")
        require_build_tools()
        paths = options.load_paths(needs_engine=False)
        mod = paths.repo / "mods" / mod_name
        game = Game.open(paths, game_root=options.game_root)
        check = game.check_version(mod, ignore_pinned_game_version=options.ignore_pinned_game_version)
        with BuildRun.create(mod, repo=paths.repo, output_root=options.output_root) as run:
            yield cls(run, check, game, options, extract_stock(game, run, list(packages)))

    def apply(self, override: AssetOverride | PackageCopy | _Transform) -> None:
        asset = self.assets[override.package]
        target = self._run.stage / "Voyage/Content" / override.destination.removeprefix("/Game/")
        workspace = self._run.scratch / f"edit-{len(self._expected)}"
        expected, changes, needs_metadata = override.write(asset, target, workspace, game=self._game)
        self._expected[override.destination] = expected
        self._script_objects |= needs_metadata
        self._changes.extend(dict(c, package=asset.package, mappingsPath=str(asset.mappings)) for c in changes)

    def _verify_stage(self) -> list[str]:
        run = self._run
        packages = list(self._expected)
        expected = {Path("Voyage/Content", p.removeprefix("/Game/")).with_suffix(ext) for p in packages
                    for ext in (".uasset", ".uexp")}
        actual = {p.relative_to(run.stage) for p in run.stage.rglob("*") if p.is_file()}
        if actual != expected:
            raise ValueError(f"Unexpected stage inventory: missing {expected - actual}, extra {actual - expected}")
        return packages

    def verify_container(self) -> dict:
        packages = self._verify_stage()
        return pack_stage(self._run, self._game, packages, expected=self._expected,
                          script_objects=self._script_objects)

    def build_candidate(self, *, layout=None, ini=None, ini_schema=None) -> Candidate:
        validation = self.verify_container()
        layout = layout or Layout(self._run.mod.name)
        stage_ini(self._run, layout, ini, ini_schema, validation)
        return package_release(
            self._run, self._game, self._check, self._changes,
            producer=self._options.producer, allow_dirty_source=self._options.allow_dirty_source,
            validation=validation, layout=layout,
        )


class StockEdits:
    """Stock package operations shared by projectless and maintained mods."""

    def override(self, package: str, *, export: str | None = None) -> AssetOverride:
        return self._declare(AssetOverride(package, export))

    def relocate(self, package: str, *, as_name: str, export: str | None = None) -> AssetOverride:
        """Stage the stock Blueprint under a new name, leaving its old slot free."""
        return self._declare(AssetOverride(package, export, Relocation(package, as_name)))

    def copy_package(self, package: str, *, to: str) -> None:
        """Keep all exported names intact, changing just the package path."""
        self._declare(PackageCopy(package, to))

    def _declare(self, edit):
        for other in self._overrides.values():
            if edit.package.casefold() == other.package.casefold():
                raise ValueError(f"Already declared: {edit.package}")
            if edit.destination.casefold() == other.destination.casefold():
                raise ValueError(f"Duplicate output package: {edit.destination}")
        self._overrides[edit.package] = edit
        return edit


@dataclass(frozen=True)
class _Transform:
    package: str
    destination: str
    recipe: Callable[[StockAsset, Path, Path], list[dict]]

    def write(self, asset, target, workspace, *, game):
        target.parent.mkdir(parents=True, exist_ok=True)
        workspace.mkdir(parents=True)
        expected = self.recipe(asset, target.with_suffix(".uasset"), workspace)
        if not isinstance(expected, list) or not expected:
            raise ValueError(f"Missing expected exports for {self.destination}")
        return expected, [dict(transform=self.destination)], True


class StockMod(StockEdits):
    """Projectless stock patch with a fresh, disposable staging context."""

    needs_engine = False

    def __init__(self, name: str, *, ini=None, ini_schema=None):
        self.name = name
        self.ini = ini_source(ini, ini_schema)
        self.layout = Layout(name, settings=self.ini is not None)
        self.ini_schema = ini_schema
        self._overrides: dict[str, AssetOverride | PackageCopy | _Transform] = {}

    def transform(self, package: str, *, recipe, to: str | None = None):
        """Write a custom stock edit and verify its declared exports after packing."""
        stock_path(package)
        virtual_path(to or package)
        self._declare(_Transform(package, to or package, recipe))

    def validate_release(self, options: InstallOptions) -> ValidatedRelease:
        return ValidatedRelease(self.layout, options)

    @contextmanager
    def _prepare(self, options: BuildOptions) -> Iterator[StockBuild]:
        outputs = [edit.destination for edit in self._overrides.values()]
        if len(set(map(str.casefold, outputs))) != len(outputs):
            raise ValueError(f"Duplicate output package in {outputs}")
        with StockBuild.open(self.name, self._overrides, options) as build:
            for override in self._overrides.values():
                build.apply(override)
            yield build

    def build(self, options: BuildOptions = BuildOptions()) -> Candidate:
        """Apply the declared stock edits, verify the packed assets and create the candidate archive."""
        with self._prepare(options) as build:
            return build.build_candidate(layout=self.layout, ini=self.ini, ini_schema=self.ini_schema)

    def verify(self, options: BuildOptions = BuildOptions()) -> dict:
        """Check an isolated override without producing a release or installing it."""
        with self._prepare(options) as build:
            result = dict(build.verify_container(), changes=build._changes,
                          steamBuildId=build._game.steam_build_id)
            report = build._run.output / "override-verification.json"
            report.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
            return dict(result, overrideReportPath=str(report))
