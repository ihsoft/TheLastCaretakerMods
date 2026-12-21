# ElectrifiedBuildings build and authoring

## Source and authoring

Create a fresh [authoring copy](../../tools/voyage_tools/docs/release-build.md#project-copies-and-editor-checks)
of `Project/Voyage.uproject`. Use [BlueprintText](../../tools/BlueprintText/docs/blueprint-workspace.md)
on the copy to edit `ModActor`, `BP_BuildingSocket` and
`Settings/BP_IniFileParser` under `/Game/Mods/ElectrifiedBuildings/`.
Keep JSON and previews in temporary workspaces.

## Build and install

Run the [producer](build_electrified_buildings.py) from the repository root.

```sh
python -B -m mods.ElectrifiedBuildings.build_electrified_buildings
```

Both editions share one cook. The producer validates both INIs against
[the settings schema](Settings/ElectrifiedBuildings.settings.json) and
returns separate `Standard` and `Expanded` results with `archivePath`
and `releaseManifestPath`. Runtime fallbacks use the Standard values.

| Download title | Canonical INI | Capacity (Wh) | Bidirectional | Added socket limit (kW) |
| --- | --- | --- | --- | --- |
| ElectrifiedBuildings — Standard | `Assets/ElectrifiedBuildings.ini` | 0 | false | 30 |
| ElectrifiedBuildings — Expanded | `Assets/Expanded/ElectrifiedBuildings.ini` | 200 | true | 0 (unlimited) |

Outputs live in separate `Standard/` and `Expanded/` run directories. Each ZIP
keeps the canonical `ElectrifiedBuildings-V<N>.zip` leaf name and has its own
manifest. Publish **both** as separate, simultaneously available downloads on
the same mod page, with the titles above and their respective player descriptions
from [README.md](README.md). Both belong to the same mod version; neither replaces
the other. They install to identical paths; players install one variant, never both.
The installed INI always has the name `ElectrifiedBuildings.ini`.

The game needs a compatible LogicMods loader. Pass the selected manifest to the
[shared installer](../../tools/voyage_tools/docs/release-installation.md#python-candidates).
It replaces the entire INI in `Voyage/Content/Paks/LogicMods` along with
the container. Save local customizations before installing.

## Validation boundary

After changes to inlet reserve handling, run the
[editor tests](Project/Tests/test_inlet_reserve.py) on a disposable copy.

```sh
python -B -m tools.voyage_tools.editor_tests mods/ElectrifiedBuildings/Project/Voyage.uproject
```

The tests supply the configured capacity directly. They check capacity and
expiry settings across repeated discovery and cleanup, including a later
capacity change by another owner. Actual energy flow and persistence require
the game.

BPT Apply establishes compilation and fresh-process equivalence; the producer
validates cook and package scope. Gameplay changes require checks of supported
controls, input/output power, inlet mode changes, reserve charging and discharge
after removing external power, rejection of ambiguous inlet matches, and cable
restoration after reload and location streaming. Check reserve persistence
across save/load and streaming separately from cable restoration. Placement changes require
visual review in game. These checks are separate from successful packaging.
