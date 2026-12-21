# Building TheNorthPack

Run the [producer](build_the_north_pack.py) from the repository root.

```sh
python -B -m mods.TheNorthPack.build_the_north_pack
```

The project supplies `ModActor`, `PanelComponent` and `Readout`. The small
heater stub is only a compile-time dependency. For edits, use a fresh
[authoring copy](../../tools/voyage_tools/docs/release-build.md#project-copies-and-editor-checks).

## Installation

The [shared installer](../../tools/voyage_tools/docs/release-installation.md#python-candidates) places the three container files in `Voyage/Content/Paks/LogicMods`. A compatible loader creates the manager from this package. When replacing the standalone prototypes, disable both `NorthBastionTemperature` and `TH5Panel` so only one manager updates each display.
