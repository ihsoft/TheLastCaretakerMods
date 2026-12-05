# More Macros architecture

## Current state

The player confirmed that the renamed More Macros candidate works in game.
See [BUILD.md](BUILD.md) for its public producer and editor dependencies.

## Goal

Extend the game's macro editor with additional actions. The first action,
Fill Tasks, collects missing materials for tracked repairs and item tasks.

## Established game contracts

DML loads `/Game/Mods/MoreMacros/ModActor` from the MoreMacros container.
The Fill Tasks catalogue entry keeps its primary asset ID and the icon at
`/Game/Mods/FillTheTasks/T_FillTasks` for existing bindings.

Each macro input in EventGraph forwards its slot to HandleMacroInput. That
function reads the slot's current binding and calls ExecuteFillTasks when
the icon identifies Fill Tasks. The FillTasks event graph owns collection
and HUD feedback. It combines repair parts, loose items and recipe
ingredients in one requirements map. Once per collection, GetMaterialSources
reads the loot subsystem's cached query for the pawn's VoyageFabricatorComponent.
It accepts valid inventories with bAllowNearbyQueries enabled and excludes
the destination backpack and types PlayerInventory, PlayerVault and Hidden,
matching the personal build menu's source filters. A missing fabricator or
empty cache yields an empty source list. Each transfer uses the current
shortfall in the backpack and the removable quantity in the matching storage
slot. The change to cached sources still needs an in-game comparison with
Gather raw materials.

The actor snapshots the result before waiting one engine frame to update the
shared VoyageMacro HUD card.
