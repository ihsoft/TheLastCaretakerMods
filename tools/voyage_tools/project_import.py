"""Stage meshes and DataAssets together, then accept only verified packages."""

from dataclasses import dataclass, field
from pathlib import Path

from .blueprint_import import _accept, _asset_file, source_packages
from .data_import import GENERATOR as DATA_GENERATOR, prepare_data_assets
from .game import Game
from .item_stubs import ItemProfile
from .mesh_import import GENERATOR as MESH_GENERATOR, MATERIAL_GENERATOR, prepare_meshes
from .native import write
from .paths import REPO


@dataclass
class ProjectUpdate:
    project: Path
    inspected: Path
    profile: ItemProfile | None = None
    before: dict = field(default_factory=dict)
    requests: dict = field(default_factory=dict)
    stubs: dict = field(default_factory=dict)
    remove: set = field(default_factory=set)
    data: dict = field(default_factory=dict)
    expected: dict = field(default_factory=dict)

    @property
    def packages(self):
        return self.requests.keys() | self.stubs.keys() | self.data.keys()

    def stage(self, copy):
        if self.profile:
            self.profile.stage(copy)
        for package in self.packages:
            target = _asset_file(copy, package)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(_asset_file(self.project, package).read_bytes())
        for package in self.remove:
            _asset_file(copy, package).unlink()

    def accept(self, mod, game, work):
        if Game.open(game_root=game.root).steam_build_id != game.steam_build_id:
            raise RuntimeError("Game changed during project refresh")
        if self.remove:
            # Other packages may have acquired new references since inspection.
            packages = source_packages(self.inspected)
            if packages != source_packages(mod.project_file) or any(
                    _asset_file(self.inspected, p).read_bytes() != _asset_file(mod.project_file, p).read_bytes()
                    for p in packages):
                raise RuntimeError("Concurrent project edit during material cleanup")
        return _accept(mod.project_file, self.project, self.packages,
                       self.before, work, native=self.profile, remove=self.remove)


def generate(mod, inspected, engine, game, work, meshes, data_assets, rows, *, stock=None, profile=None):
    from tools.UnrealEditorSupport.project_support import run_in_fresh_project
    from .project import copy_project

    project = copy_project(mod.mod, work / "Project", project_file=mod.project_file, game=game,
                           empty_content=not (mod.project_file.parent / "Content").exists())
    if stock:
        stock.stage_parents(project)
    if data_assets and not profile:
        profile = ItemProfile.pending(inspected, game, mod._data_imports, importing=True)
    if profile:
        profile.stage(project)
    before = {}
    for package in meshes | data_assets:
        target = _asset_file(project, package)
        checked = _asset_file(inspected, package)
        if checked.is_file():
            before[_asset_file(mod.project_file, package)] = checked.read_bytes()
        target.unlink(missing_ok=True)  # Only in the disposable authoring copy.
    requests, stubs, remove = prepare_meshes(mod, game, work, meshes, rows)
    data, expected = prepare_data_assets(mod, game, project, work, data_assets)
    for package in remove:
        before[_asset_file(mod.project_file, package)] = _asset_file(inspected, package).read_bytes()
    write(project.parent / "sources.json", dict(assets=requests, build=game.steam_build_id,
          generator=MESH_GENERATOR, stubs=stubs, materialGenerator=MATERIAL_GENERATOR,
          dataAssets=data, dataGenerator=DATA_GENERATOR))
    providers = [REPO / "tools/UnrealStockBlueprint/UnrealStockBlueprint.uplugin"] if data else []
    run_in_fresh_project(project, engine, work / "author", providers,
                         Path(__file__).with_name("_import_sources.py"), [])
    if not (project.parent / "sources-saved.txt").exists():
        raise RuntimeError(f"Project import did not finish: {work}")
    return ProjectUpdate(project, inspected, profile, before=before, requests=requests, stubs=stubs,
                         remove=remove, data=data, expected=expected)
