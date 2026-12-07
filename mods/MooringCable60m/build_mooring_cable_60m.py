if __name__ == "__main__" and not __package__:
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools.voyage_tools import StockMod, cli


def main():
    mod = StockMod("MooringCable60m")
    socket = mod.override("/Game/Blueprints/Cables/BP_MooringCable_Socket_Male",
                          export="VoyageModuleSocketView_GEN_VARIABLE")
    socket.require("IntegratedCable.ObjectPath", "/Game/Data/Assets/Cable/DA_Cable_Mooring.0")
    socket.replace("IntegratedCableLength", expect=2000, value=6000)

    cable = mod.relocate("/Game/Blueprints/Cables/BP_ModuleCable_Mooring",
                         as_name="BP_ModuleCable_Orig060")
    cable.require("CableSnapLength", 2000)
    cable.add("MaxLengthBase", inherited=2000, value=6000)

    # Keep the original class path for saved cables. The generated child allows
    # 60 m with a free end and restores the stock 20 m limit once both ends attach.
    cable.create_child(
        generator="GenerateMooring",
        require_functions=("ReceiveBeginPlay", "MooringRefreshLimit"),
    )

    candidate = mod.build()
    cli.print_result(candidate.summary())


if __name__ == "__main__":
    with cli.no_arguments():
        main()
