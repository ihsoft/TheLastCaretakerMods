# Nested widgets and instance access

[AssetNav query index](../AGENTS.md)

## Check nested widget overrides

A package path can lead through a widget's class defaults even when the
owner overrides a property on its nested widget. Use `--overrides` to find
those owners, `get` to see the value being shadowed and `evidence` to
verify both links on the same owner.

```powershell
python -m tools.asset_nav search ItemWidgetClass --type BP_VoyageTaskListWidget_C --overrides
python -m tools.asset_nav get BP_PlayingWidget ItemWidgetClass --object TaskListWidget
python -m tools.asset_nav get BP_VoyageTaskViewWidget ItemWidgetClass --object TaskListWidget_1
python -m tools.asset_nav users BP_VoyageTaskListWidget --depth 2
python -m tools.asset_nav evidence BP_PlayingWidget BP_VoyageTaskListWidget
python -m tools.asset_nav evidence BP_PlayingWidget BP_VoyageTaskItemLargeWidget_Hud
```

Match `/Class` and `/Properties/ItemWidgetClass/ObjectPath` by source package
and `ordinal`. In `BP_PlayingWidget`, the nested `TaskListWidget` selects
`BP_VoyageTaskItemLargeWidget_Hud` over the class default
`BP_VoyageTaskItemLargeWidget`. Compare with `TaskListWidget_1` in
`BP_VoyageTaskViewWidget`, which inherits the default. Verify each owner
with [strict inspection](../../voyage_tools/docs/asset-inspection.md#strict-python-inspection).
Ordinals are local to a package. Serialized overrides alone cannot establish
live widget state.

## Instance access paths

Use `access` when you know the owning Blueprint and the widget class but
need a path to an instance. Supply two package names or full package paths.
Results are static candidates in order of increasing field count.

```powershell
python -m tools.asset_nav access BP_VoyageHUD BP_VoyageTaskListWidget
python -m tools.asset_nav access BP_VoyageCentralWidget BP_VoyageTaskListWidget
python -m tools.asset_nav methods PlayerController --name GetHUD
```

The first query starts with an existing HUD. `GetHUD` returns the base
`HUD` type. Check the actual player controller, HUD validity and subclass
before using the following steps.

1. The HUD class default selects `BP_PlayingWidget` through
   `GameStateTopWidgetClasses["Playing"]`. Its key is a string.
   The candidate **instance** lookup is `GameStateTopWidgets["Playing"]`,
   keyed by name. Both declarations constrain the same widget base type.
   Verify that the game populated the entry under that key and that the
   object is valid and of the expected class.
2. On that object, check `TaskListWidget`. The declared field on
   `VoyageGameStateWidget` and the [nested widget](#check-nested-widget-overrides)
   in the Playing tree agree on the type. The second query instead goes
   through `BP_VoyageTaskViewWidget.TaskListWidget_1` on the Tasks screen.
   Both paths end at the same class. Check the bound widget on the right owner.

Read `steps` to evaluate each match. `requires` lists runtime checks still open.

- `paired-fields` links a class selector to a possible object field by
  owner, naming convention (`XClass` and `X`, or `XClasses` and `Xs`),
  compatible shape and matching registered value class. `selection.source`
  identifies the effective serialized default. `selection.entry` is the
  zero-based map entry. Only string and name keys are supported.
- `tree-and-name` requires a unique widget name matching an object field.
  `template.treeExports` follows the generated class, widget tree, root and
  panel slot/content links to the template export. `tree-name-and-type`
  also checks the registered field type against the child class hierarchy.

`--depth` defaults to four field accesses. `--limit` defaults to 20 paths.
The search skips cycles and cannot follow arbitrary assignments, factory
calls or dynamically added children. With mapping-only coverage, paired
fields are unavailable. For an older catalog run plain `build` to add
field types without rescanning packages. Empty results leave access open.

**A path cannot establish live state or subscriptions.** The
[Fill Tasks example](../../../mods/MoreMacros/ARCHITECTURE.md#fill-tasks) records
the separate in-game verification. A successful direct refresh does not
explain a missed notification.
