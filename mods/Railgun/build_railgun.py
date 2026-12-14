"""Build Railgun and its item and skill catalogue from the Unreal project."""

from pathlib import Path

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import CookSettings, UPluginMod, cli


def main():
    root = Path(__file__).resolve().parent
    mod = UPluginMod(root / "Project/Voyage.uproject",
                     cook_settings=CookSettings(embed_material_shaders=True,
                                                target_d3d_shaders=True),
                     ini="Assets/Railgun.ini", ini_schema="Railgun.settings.json")
    # The project supplies the catalogue tags. Ship the material shaders with the meshes.
    cli.print_result(mod.build().summary())


if __name__ == "__main__":
    with cli.no_arguments():
        main()
