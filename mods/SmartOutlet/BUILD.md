# Smart Outlet build and authoring

`Project/Voyage.uproject` owns release assets and editor dependencies.
Export `/Game/Mods/SmartOutlet/` into a temporary BPT workspace for review.
`Assets/SmartOutlet.ini` is the
distributable settings file. Mod-level `Settings/` owns settings-template
validation; Unreal fixtures live in `Project/Tests/`.

## Build and validation

Run the [producer](build_smart_outlet.py) from the repository root.

```sh
python -B -m mods.SmartOutlet.build_smart_outlet
```

For changes to the controller, interaction, parser or distributed defaults,
run the [editor checks](Project/Tests/ValidateEditor.py).

```sh
python -B -m tools.voyage_tools.editor_tests mods/SmartOutlet/Project/Voyage.uproject
```

The runner [validates the template](Settings/validate_template.py) including
section names, threshold ordering and material slots. It exercises the
[controller and research logic](#validation-boundary) in one editor session.

## Installation and settings

Pass the producer's `releaseManifestPath` to the [shared installer](../../tools/release-installation.md#python-candidates).
DML is required. Installation replaces the complete `SmartOutlet.ini` in
`Voyage/Content/Paks/LogicMods`. Save local customizations before installing.
Use `--validate-only` for a read-only check.

## Authoring

Create a fresh [authoring copy](../../tools/release-build.md#project-copies-and-editor-checks)
and edit `/Game/Mods/SmartOutlet/` using the
[BlueprintText workflow](../../tools/blueprint-workspace.md).

Before transferring authoring changes back, compare the maintained sources
with the starting snapshot and resolve concurrent edits. Review and transfer
only intended saved assets (plus intentionally authored source/config changes),
following
[project ownership](../../docs/unreal-project-rule.md). Runtime package paths
remain `/Game/Mods/SmartOutlet/` regardless of the working directory.

## Validation boundary

The editor checks exercise mode selection and hints, saved tags, restoration
of the port type and bandwidth, and research changes. The producer validates
the packaged INI. Test live interaction, HUD visibility, threshold switching,
notifications and cleanup in game.

For persistence, close an output in smart mode and reload with a connected
load. Check actual flow as well as the indicator. Return to Normal and
check that the port policy and original bandwidth are restored. Reconnect
and verify that resource transfer resumes where the stock policy allows it.
Recheck affected identities and notification behavior when the native contract
changes. Technical identity changes require a fresh DML discovery/load check.
Candidate acceptance belongs to release evidence under the
[shared release workflow](../../docs/release-and-installation-rule.md).
