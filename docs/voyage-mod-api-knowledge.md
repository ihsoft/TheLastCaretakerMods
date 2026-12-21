# Built-in Voyage mod support

**Disabled by default on Steam build 27464364.** Without `-withmods`, the
game skips local mod discovery and content loading as well as the Mods UI.
Installing a `voyagemod.json` folder alone cannot enable a mod on a normal
launch. The flag gates both provider setup in `VoyageModSubsystem` and
discovery in `VoyageModContentSubsystem`.

For releases that must work with ordinary launch options, keep using the
existing [Unreal content plugin](voyage-cooked-asset-toolchain-knowledge.md#additive-content-plugin-registries)
or [LogicMod with a compatible loader](voyage-cooked-asset-toolchain-knowledge.md#logicmod-entry-and-installation)
as appropriate. Neither mechanism depends on this flag.

## Local discovery and Tier 1

With `-withmods`, the local provider searches `Voyage/Mods/`.
`-ModsDir=<directory>` adds a search root containing mod folders. It does
not enable the loader. Place the manifest at `<root>/<modId>/voyagemod.json`.
Check `Voyage/Saved/Logs/Mods/<modId>.log`
under the user's local application data for the selected source and status.

The game recognizes the following manifest format. A local Tier 1 mod with
one log is visible in the Mods UI with its content count and an `[Ok]`
diagnostic. This establishes discovery and recognition only.

| Field | Format |
| --- | --- |
| `schema`, `apiVersion` | Integer `1` and string `"1.6"` on this build |
| `modId` | Same as the folder name, 3–32 characters from `a-z`, `0-9`, `_`. The loader rejects `global` and names ending in `_p`. |
| `name`, `author`, `description` | Display strings |
| `version` | String in `major.minor.patch` form |
| `tier` | Integer `1` for data files or `2` for cooked content |
| `dependencies` | Array, empty for a standalone mod |
| `content` | JSON definitions, including `logs` and `quests` |

For a discovery check, a `content.logs` entry can use
`{"id":"sample","file":"Logs/sample.json"}`. The file path is relative to
the mod folder. The Mods UI count does not establish journal unlock behavior.

## Tier 2 and the two registries

The following contracts come from the shipping loader and reflected types.
End-to-end Tier 2 loading has not been verified in game.

1. Under the mod folder, the loader looks for `Paks/<modId>.pak`. The
   cooked packages use the corresponding IoStore container. The PAK must
   expose `Voyage/Plugins/<modId>/AssetRegistry.bin` at mount time. The
   loader checks the registry's package paths against `/<modId>/` and
   appends its contents to Unreal's asset registry. A catalogue of
   `/Game/...` packages or stock replacements does not fit this namespace.
2. Voyage discovers subclasses of `UVoyageModDefinition` in the mounted
   content, translates definitions into game objects and registers primary
   asset IDs with the Asset Manager. The recognized definitions cover
   items, modules, quests, locations and loot injection. Registry membership
   alone does not establish gameplay registration for an arbitrary class.

## Blueprint entry points and saves

The loader validates Blueprint calls and checks that extension and script
classes belong to the mod. No general equivalent of DML's automatic
`ModActor` creation was identified in this path.

- A module definition's `Extension` uses `AVoyageModModuleExtension`.
  `OnModuleReady` belongs to a particular module instance.
- A location's level streams according to player proximity.
- A quest can specify `startsOn: ["load"]` and a `Script` derived from
  `UVoyageModQuestScript`. The script is a UObject with world and player
  access. The dispatcher distinguishes `OnQuestStarted` from
  `OnQuestLoaded` when restoring an active quest. A completed quest does
  not restart on load. A quest needs at least one countable task.

Quest IDs are local to a mod. Use 1–64 characters from `a-z`, `0-9`, `_`.
The game forms `<modId>.<questId>` and skips a second declaration of the
same ID within one mod.

An active quest leaves persistent player progress. The game's built-in
checks for `ref_quest_gone.lost` explicitly expect that progress to survive
loading without the mod and to appear in the next save. Those checks do
not establish script recovery after reinstalling the mod. Spawning an actor
from a quest script and restoring it across removal and reinstallation
remain unverified in game.
