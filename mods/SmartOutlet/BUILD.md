# Smart Outlet build and authoring

`Project/Voyage.uproject` owns release assets and editor dependencies.
Export `/Game/Mods/SmartOutlet/` into a temporary BPT workspace for review.
[`Assets/SmartOutlet.ini`](Assets/SmartOutlet.ini) is the distributable settings
file. The [settings schema](Settings/SmartOutlet.settings.json) defines the
checks applied during packaging. Unreal fixtures live in `Project/Tests/`.

## Build and validation

Run the [producer](build_smart_outlet.py) from the repository root.

```sh
python -B -m mods.SmartOutlet.build_smart_outlet
```

After editing the distributed INI or its format, run the
[shared validator](../../tools/docs/mod-setup.md#sectioned-ini) without Unreal.
It checks the global switch, section name format, threshold ordering and
material slots. Verify actual owner names separately, including case.

```sh
python -B -m tools.voyage_tools validate-settings --schema mods/SmartOutlet/Settings/SmartOutlet.settings.json --ini mods/SmartOutlet/Assets/SmartOutlet.ini
```

For changes to profile loading, switching, socket state or research, run the
[editor checks](Project/Tests/test_outlet.py) together in one editor session.

```sh
python -B -m tools.voyage_tools.editor_tests mods/SmartOutlet/Project/Voyage.uproject
```

## Installation and settings

Pass the producer's `releaseManifestPath` to the [shared installer](../../tools/voyage_tools/docs/release-installation.md#python-candidates).
A LogicMods loader is required at runtime. Installation replaces the complete
`SmartOutlet.ini` in
`Voyage/Content/Paks/LogicMods`. Save local customizations before installing.
Use `--validate-only` for a read-only check.

## Authoring

Create a fresh [authoring copy](../../tools/voyage_tools/docs/release-build.md#project-copies-and-editor-checks)
and edit `/Game/Mods/SmartOutlet/` using the
[BlueprintText workflow](../../tools/BlueprintText/docs/blueprint-workspace.md).

Before transferring authoring changes back, compare the maintained sources
with the starting snapshot and resolve concurrent edits. Review and transfer
only intended saved assets (plus intentionally authored source/config changes),
following
[project ownership](../../docs/unreal-project-rule.md). Runtime package paths
remain `/Game/Mods/SmartOutlet/` regardless of the working directory.

## Validation boundary

The profile checks call `ModActor.LoadSettings` with a temporary INI and
look up both directions through `GetStorageProfile` using a test actor's
Blueprint class. They check percentage conversion, material slots and
whether an invalid input rule leaves the output available.

The switching checks supply the fill fraction directly. The controller checks
exercise the full Normal → Input → Output → Normal cycle and the fallback
when a mode disappears. They close and reopen one socket, recreating the
controller after each change to check its state independently of a second
socket. Other cases cover directional limits, restoration and research ownership.
Check the shipped profiles against real storage classes in game, including
settings after restart, event delivery, resource flow, interaction, HUD
hints and cleanup.

For persistence, close an output in smart mode and reload with a connected
load. Check actual flow as well as the indicator. Return to Normal and
check that the port policy and original bandwidth are restored. Reconnect
and verify that resource transfer resumes where the stock policy allows it.
Recheck affected identities and notification behavior when the native contract
changes. After an identity change, verify fresh discovery and loading with
the target loader.
Candidate acceptance belongs to release evidence under the
[shared release workflow](../../docs/release-and-installation-rule.md).
