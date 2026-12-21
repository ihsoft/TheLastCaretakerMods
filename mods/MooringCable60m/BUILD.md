# Building and editing MooringCable60m

Follow the [Python build setup](../../tools/voyage_tools/docs/release-build.md#python-builds)
and set `game_root` and `engine_root`. The UE 5.8 editor support modules
compile on first use.

From the repository root, run

```text
python -B -m mods.MooringCable60m.build_mooring_cable_60m
```

The [producer](build_mooring_cable_60m.py) checks and cooks a copy of
[the project](Project/Voyage.uproject) in one editor process when the inputs
are current. If it needs to [refresh stock Blueprints](../../tools/voyage_tools/docs/release-build.md#importing-editable-stock-blueprints),
it updates the maintained project before taking a fresh copy for cook.
On a Steam build change, review both the imported assets and the
[generated Voyage module](ARCHITECTURE.md#editor-input-provenance) before
committing. Keep the generated header and source together.
Keep any edits you want to carry forward in the import recipe or reapply them
after refresh. The importer does not merge manual edits across game versions.

## Edit the length

Use [BlueprintText](../../tools/BlueprintText/docs/blueprint-workspace.md) on a working copy
of the project. Leave `assetMetadata` intact and set both values in
centimeters. Changing the Python import recipe alone leaves the values in
current Blueprints unchanged.

| Package under `/Game/Blueprints/Cables/` | Value to edit |
| --- | --- |
| `BP_ModuleCable_Mooring` | Class default `MaxLengthBase` |
| `BP_MooringCable_Socket_Male` | `IntegratedCableLength` on the `VoyageModuleSocketView` component template |

Review the saved assets after Apply. Text round trips can round small
transform and physics values and omit the empty inherited component handler.
Transfer only the intended assets back to the maintained project and rebuild.
Leave the [base cable and other dependencies](ARCHITECTURE.md#editor-input-provenance)
out of the release.

## Verify and install

The candidate's `validationSummaryPath` lists the packaged assets. Expect
exactly the two packages above. Use the returned `releaseManifestPath` with
the [shared installer](../../tools/voyage_tools/docs/release-installation.md#python-candidates).
In the game, check deployment to 60 meters both with a free end and with
both ends connected. Towing stretch is separate from the deployment limit.
