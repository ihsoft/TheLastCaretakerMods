# Native DataAsset readback

From Python call
`tools.project_assets.read_data_asset(project, package, expected_class, output, engine=None)`.

Use `python -B -m tools.project_assets read-data-asset` on a saved working project.
It reads one native DataAsset and its owned objects through
Unreal reflection, with an exact expected class. It never saves asset packages.
Both the project and a fresh output directory must be below repository `Tmp/`.
Linked paths are rejected. The operation owns the Unreal queue, prepares declared
native dependencies and BPT through the shared workspace `Prepare` operation,
then attaches its shared reader plugin. Callers do not prepare the project first.

```powershell
$native = python -B -m tools.project_assets read-data-asset `
  --project Tmp/Example/build/Project/Voyage.uproject `
  --package /Game/Mods/Example/DA_Item --expected-class /Script/Voyage.VoyageItem `
  --engine '<selected engine root>' `
  --output Tmp/Example/build/native-item | ConvertFrom-Json
```

On success, `readbackPath` points to `native.json`. The output also retains
preparation and editor diagnostics. A missing asset, mismatched class,
unsupported property or duplicate owned-object name fails the operation.
Inspect the reported log and check the project's native dependencies.

For editing and review use the shared
[BPT DataAsset workflow](../../BlueprintText/docs/blueprint-workspace.md#edit-an-existing-dataasset).
