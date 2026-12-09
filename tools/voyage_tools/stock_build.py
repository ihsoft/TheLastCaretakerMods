"""Build declared stock overrides and their optional Blueprint children."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
import json
from pathlib import Path

from tools.unreal_coordination import engine_slot

from .assets import StockAsset, extract_stock
from .archive import Layout
from .build import BuildOptions, BuildRun
from .child import BlueprintChild
from .game import BuildCheck, Game
from .paths import ToolPaths
from .properties import AssetOverride
from .relocation import Relocation
from .release import Candidate, pack_stage, package_release
from .installation import InstallOptions, ValidatedRelease
from .settings import ini_source, stage_ini


@dataclass
class StockBuild:
    _run: BuildRun
    _check: BuildCheck
    _game: Game
    _options: BuildOptions
    assets: dict[str, StockAsset]
    _engine_root: Path | None = None
    _changes: list[dict] = field(default_factory=list, init=False)
    _expected: dict[str, list[dict]] = field(default_factory=dict, init=False)
    _script_objects: bool = field(default=False, init=False)
    _children: dict[str, BlueprintChild] = field(default_factory=dict, init=False)

    @classmethod
    @contextmanager
    def open(
        cls, mod_name: str, packages: Iterable[str], options: BuildOptions = BuildOptions(),
        *, needs_engine: bool = False,
    ) -> Iterator["StockBuild"]:
        if not mod_name or Path(mod_name).name != mod_name or mod_name == "..":
            raise ValueError(f"Expected a mod name: {mod_name}")
        paths = ToolPaths.load()
        mod = paths.repo / "mods" / mod_name
        game = Game.open(paths, game_root=options.game_root)
        check = game.check_version(mod, ignore_pinned_game_version=options.ignore_pinned_game_version)
        engine = paths.require("engine_root", override=options.engine_root) if needs_engine else None
        with engine_slot(f"Build {mod_name}") if needs_engine else nullcontext():
            with BuildRun.create(mod, repo=paths.repo, output_root=options.output_root) as run:
                yield cls(run, check, game, options, extract_stock(game, run, list(packages)), engine)

    def apply(self, override: AssetOverride) -> None:
        asset = self.assets[override.package]
        target = self._run.stage / "Voyage/Content" / override.destination.removeprefix("/Game/")
        workspace = self._run.scratch / f"edit-{len(self._expected)}"
        expected, changes, needs_metadata = override.write(asset, target, workspace, game=self._game)
        self._expected[override.destination] = expected
        self._script_objects |= needs_metadata
        self._changes.extend(dict(c, package=asset.package, mappingsPath=str(asset.mappings)) for c in changes)

        if child := override.child:
            if self._engine_root is None:
                raise ValueError("Child generation requires an Unreal build session")
            child.cook(self._run, self._engine_root, len(self._children))
            self._children[child.parent.source] = child

    def _verify_stage(self) -> list[str]:
        run = self._run
        packages = [*self._expected, *self._children]
        expected = {Path("Voyage/Content", p.removeprefix("/Game/")).with_suffix(ext) for p in packages
                    for ext in (".uasset", ".uexp")}
        actual = {p.relative_to(run.stage) for p in run.stage.rglob("*") if p.is_file()}
        if actual != expected:
            raise ValueError(f"Unexpected stage inventory: missing {expected - actual}, extra {actual - expected}")
        return packages

    def verify_container(self) -> dict:
        packages = self._verify_stage()
        return pack_stage(self._run, self._game, packages, expected=self._expected,
                          script_objects=self._script_objects, children=self._children)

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
    """Stock package operations available in a temporary or maintained project."""

    def override(self, package: str, *, export: str | None = None) -> AssetOverride:
        return self._declare(AssetOverride(package, export))

    def relocate(self, package: str, *, as_name: str, export: str | None = None) -> AssetOverride:
        """Stage the stock Blueprint under a new name, leaving its old slot free."""
        return self._declare(AssetOverride(package, export, Relocation(package, as_name)))

    def _declare(self, edit: AssetOverride) -> AssetOverride:
        for other in self._overrides.values():
            if edit.package.casefold() == other.package.casefold():
                raise ValueError(f"Already declared: {edit.package}")
            if edit.destination.casefold() == other.destination.casefold():
                raise ValueError(f"Duplicate output package: {edit.destination}")
        self._overrides[edit.package] = edit
        return edit


class StockMod(StockEdits):
    """Projectless stock patch with a fresh, disposable staging context."""

    def __init__(self, name: str, *, ini=None, ini_schema=None):
        self.name = name
        self.ini = ini_source(ini, ini_schema)
        self.layout = Layout(name, settings=self.ini is not None)
        self.ini_schema = ini_schema
        self._overrides: dict[str, AssetOverride] = {}

    def validate_release(self, options: InstallOptions) -> ValidatedRelease:
        return ValidatedRelease(self.layout, options)

    @property
    def needs_engine(self) -> bool:
        return any(edit.child for edit in self._overrides.values())

    @contextmanager
    def _prepare(self, options: BuildOptions) -> Iterator[StockBuild]:
        outputs = [edit.destination for edit in self._overrides.values()]
        outputs.extend(edit.package for edit in self._overrides.values() if edit.child)
        if len(set(map(str.casefold, outputs))) != len(outputs):
            raise ValueError(f"Duplicate output package in {outputs}")
        with StockBuild.open(self.name, self._overrides, options, needs_engine=self.needs_engine) as build:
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
