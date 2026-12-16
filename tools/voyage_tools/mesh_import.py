"""Refresh declared editor StaticMeshes from the installed game."""

from dataclasses import asdict, dataclass, field
from pathlib import Path

from .assets import virtual_path
from .blueprint_import import source_dependencies
from .game import Game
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
    normal_precision: int | None = None
    fallback_percent_triangles: float | None = None

    def __post_init__(self):
        fraction = self.fallback_percent_triangles
        if fraction is not None and not 0 < fraction <= 1:
            raise ValueError("Expected a fallback triangle fraction in (0, 1]")


def nanite_settings(source):
    """Apply and verify the same settings in the authoring and cooking editors."""
    import unreal

    settings = dict(enabled=True, explicit_tangents=False, keep_percent_triangles=1.0,
                    trim_relative_error=0.0)
    for key in ("position_precision", "normal_precision"):
        if source[key] is not None:
            settings[key] = source[key]
    if source["fallback_percent_triangles"] is not None:
        settings.update(generate_fallback=unreal.NaniteGenerateFallback.ENABLED,
                        fallback_target=unreal.NaniteFallbackTarget.PERCENT_TRIANGLES,
                        fallback_percent_triangles=source["fallback_percent_triangles"],
                        fallback_relative_error=0.0)
    return settings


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


def prepare_meshes(mod, game, work, needed, rows):
    requests = {}
    for index, package in enumerate(sorted(needed)):
        directory = work / f"mesh-{index}"
        directory.mkdir(parents=True)
        source = mod._mesh_recipes[package](MeshRecipeContext(game, package, directory))
        if not isinstance(source, MeshSource) or not source.materials:
            raise ValueError(f"Expected a MeshSource with material bindings for {package}")
        glb = source.glb.resolve(strict=True)
        if glb.suffix.lower() != ".glb" or not glb.is_file():
            raise ValueError(f"Expected a GLB for {package}")
        requests[package] = dict(asdict(source), glb=str(glb))
    stubs, remove = _material_plan(rows, requests, game)
    return requests, stubs, remove
