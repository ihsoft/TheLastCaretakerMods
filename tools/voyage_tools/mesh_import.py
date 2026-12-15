"""Refresh declared editor StaticMeshes from the installed game."""

from dataclasses import asdict, dataclass, field
from pathlib import Path

from .assets import virtual_path
from .blueprint_import import _accept, _asset_file, source_dependencies, source_packages
from .game import Game
from .native import write
from .static_mesh import MESH_CLASS

GENERATOR = "StaticMesh"
MATERIAL_GENERATOR = "StaticMeshMaterial"
MATERIAL_CLASSES = {"Material", "MaterialInstanceConstant"}


@dataclass(frozen=True)
class MeshRecipeContext:
    game: Game
    package: str
    work: Path


@dataclass(frozen=True)
class MeshSource:
    """One GLB and its project materials. Geometry uses glTF units, editor settings use cm."""
    glb: Path
    materials: dict[str, str]
    boxes: tuple = ()
    sockets: dict = field(default_factory=dict)
    placement_floor: float | None = None
    position_precision: int | None = None


def pending_meshes(rows, build, targets, adopt=()):
    declared = {p.casefold(): p for p in targets}
    for name in rows:
        if name.casefold() in declared and name != declared[name.casefold()]:
            raise ValueError(f"StaticMesh path differs only by case: {name}")
    pending = set(targets) - rows.keys()
    for package in targets:
        row = rows.get(package)
        if row is None:
            if package in adopt:
                raise ValueError(f"Cannot adopt a missing StaticMesh: {package}")
            continue
        if row["role"] != "unclassified" or row["class"] != MESH_CLASS:
            raise ValueError(f"Expected a project StaticMesh at {package}")
        owner, stamp = row.get("generator"), row.get("build")
        if not owner and not stamp:
            if package not in adopt:
                raise ValueError(f"Unmanaged StaticMesh {package}. Review the recipe and use "
                                 "mod.adopt_static_meshes(package) once to regenerate it.")
            pending.add(package)
        elif owner != GENERATOR or not stamp or not stamp.isascii() or not stamp.isdecimal() or package in adopt:
            raise ValueError(f"Conflicting or invalid StaticMesh metadata: {package}")
        elif stamp != build:
            pending.add(package)
    return pending


def _material_plan(rows, requests, game):
    wanted = {p for source in requests.values() for p in source["materials"].values()}
    paths = {p.casefold(): p for p in rows.keys() | requests.keys()}
    for package in sorted(wanted):
        virtual_path(package)
        if paths.setdefault(package.casefold(), package) != package or package in requests:
            raise ValueError(f"Material conflicts with another project package: {package}")

    previous = set()
    for package in requests:
        row = rows.get(package, {})
        if row.get("generator") == GENERATOR and row.get("dependencies"):
            previous.update(source_dependencies(row, package))

    remove = set()
    for package in previous - wanted:
        row = rows.get(package, {})
        if row.get("generator") != MATERIAL_GENERATOR or row.get("role") != "stub":
            continue
        if row["class"] not in {"/Script/Engine." + kind for kind in MATERIAL_CLASSES}:
            raise ValueError(f"Unexpected generated material class at {package}")
        # Require positive evidence from the original project. An empty registry
        # result is not evidence that the package is safe to delete.
        users = set(row.get("referencers", ()))
        if users and users <= requests.keys():
            remove.add(package)

    missing = wanted - rows.keys()
    created = {}
    if missing:
        with game.open_assets() as reader:
            for package in sorted(missing):
                name = package.rsplit("/", 1)[1]
                kinds = [o["Type"] for o in reader.load(package).objects if o["Name"] == name]
                if len(kinds) != 1 or kinds[0] not in MATERIAL_CLASSES:
                    raise ValueError(f"Expected a stock material at {package}, found {kinds}")
                created[package] = kinds[0]
    return created, remove


@dataclass
class MeshUpdate:
    project: Path
    before: dict
    requests: dict
    stubs: dict
    remove: set
    inspected: Path

    def stage(self, copy):
        for package in self.requests.keys() | self.stubs.keys():
            target = _asset_file(copy, package)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(_asset_file(self.project, package).read_bytes())
        for package in self.remove:
            _asset_file(copy, package).unlink()

    def accept(self, mod, game, work):
        if Game.open(game_root=game.root).steam_build_id != game.steam_build_id:
            raise RuntimeError("Game changed during StaticMesh refresh")
        if self.remove:
            # Other packages may have acquired new references since inspection.
            packages = source_packages(self.inspected)
            if packages != source_packages(mod.project_file) or any(
                    _asset_file(self.inspected, p).read_bytes() != _asset_file(mod.project_file, p).read_bytes()
                    for p in packages):
                raise RuntimeError("Concurrent project edit during material cleanup")
        return _accept(mod.project_file, self.project, self.requests.keys() | self.stubs.keys(),
                       self.before, work, remove=self.remove)


def generate(mod, inspected, engine, game, work, needed, rows):
    from tools.UnrealEditorSupport.project_support import run_in_fresh_project
    from .project import copy_project

    project = copy_project(mod.mod, work / "Project", project_file=mod.project_file, game=game,
                           empty_content=not (mod.project_file.parent / "Content").exists())
    before, requests = {}, {}
    for index, package in enumerate(sorted(needed)):
        directory = work / f"mesh-{index}"
        directory.mkdir(parents=True)
        target = _asset_file(project, package)
        checked = _asset_file(inspected, package)
        if checked.is_file():
            before[_asset_file(mod.project_file, package)] = checked.read_bytes()
        if target.is_file():
            target.unlink()  # Only the disposable copy. Require a newly created asset.
        source = mod._mesh_recipes[package](MeshRecipeContext(game, package, directory))
        if not isinstance(source, MeshSource) or not source.materials:
            raise ValueError(f"Expected a MeshSource with material bindings for {package}")
        glb = source.glb.resolve(strict=True)
        if glb.suffix.lower() != ".glb" or not glb.is_file():
            raise ValueError(f"Expected a GLB for {package}")
        requests[package] = dict(asdict(source), glb=str(glb))
    stubs, remove = _material_plan(rows, requests, game)
    for package in remove:
        before[_asset_file(mod.project_file, package)] = _asset_file(inspected, package).read_bytes()
    write(project.parent / "meshes.json", dict(assets=requests, build=game.steam_build_id,
          generator=GENERATOR, stubs=stubs, materialGenerator=MATERIAL_GENERATOR))
    run_in_fresh_project(project, engine, work / "author", [],
                         Path(__file__).with_name("_import_meshes.py"), [])
    if not (project.parent / "meshes-saved.txt").exists():
        raise RuntimeError(f"StaticMesh import did not finish: {work}")
    return MeshUpdate(project, before, requests, stubs, remove, inspected)
