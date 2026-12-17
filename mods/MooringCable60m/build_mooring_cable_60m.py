from pathlib import Path

if __name__ == "__main__" and not __package__:
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import PatchMod, cli

PROJECT = Path(__file__).parent / "Project/Voyage.uproject"


def main():
    mod = PatchMod(PROJECT)
    # These defaults apply only when importing missing assets or a new game build.
    # The socket sets the deployed cable's length limit. The cable class also caps it.
    socket = mod.import_blueprint("/Game/Blueprints/Cables/BP_MooringCable_Socket_Male")
    cable_view = socket.component("VoyageModuleSocketView")
    cable_view.precondition("IntegratedCable.ObjectPath", "/Game/Data/Assets/Cable/DA_Cable_Mooring.0")
    cable_view.precondition("IntegratedCableLength", "<=", 6000)
    cable_view.replace("IntegratedCableLength", 6000)

    cable = mod.import_blueprint("/Game/Blueprints/Cables/BP_ModuleCable_Mooring")
    cable.precondition("MaxLengthBase", "<=", 6000)
    cable.replace("MaxLengthBase", 6000)

    candidate = mod.build(refresh_blueprints=True)
    cli.print_result(candidate.summary())


if __name__ == "__main__":
    with cli.no_arguments():
        main()
