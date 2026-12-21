"""Build the compact chamber and register its independent item and skill."""
from pathlib import Path

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from mods.BuildableLazarusRack.chamber_mesh import make_chamber
from tools.voyage_tools import UPluginMod, cli

PROJECT = Path(__file__).parent / "Project/Voyage.uproject"
MESH = "/Game/Mods/BuildableLazarusRack/SM_CompactLazarusRack"


def chamber_mod():
    mod = UPluginMod(PROJECT)
    mod.derive_static_mesh(MESH, recipe=make_chamber)
    mod.require_static_mesh(MESH, min_nanite_triangles=1)
    return mod


def build():
    return chamber_mod().build().summary()


if __name__ == "__main__":
    with cli.no_arguments():
        cli.print_result(build())
