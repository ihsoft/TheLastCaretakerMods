from tools.voyage_tools import DmlMod

mod = DmlMod(
    "ContainerLidLabel",
    assets=("BP_ContainerLidDisplay", "BFL_ContainerTypes"),
    ini_schema="ContainerLidLabel.settings.json",
)
