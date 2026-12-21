# Build the HelloMacro example

For editing, create a working copy with `UPluginMod.copy_project()` as
described in [Voyage primary assets](../../tools/voyage_tools/docs/release-build.md#voyage-primary-assets).
This supplies the base class used by the example's macro declaration.
Keep the definition under `/Game/Data/Assets/Macros/` when adapting it.

Configure the engine and game paths in [Voyage Tools](../../tools/voyage_tools/docs/release-build.md#python-builds). From the repository root run

```powershell
python -B mods/HelloMacro/build_hello_macro.py
```

Use the returned `releaseManifestPath` after closing the game. For an uncommitted candidate run

```powershell
python -B -m tools.voyage_tools.install --release-manifest "<releaseManifestPath>" --allow-dirty-source
```

Install [More Macros V2](../MoreMacros/BUILD.md#installation-and-upgrades)
and the example. Load a world, select **Inventory → Hello World**, bind a
free slot and press it twice on foot. Check the HUD result on each press
and try Fill Tasks on its own slot.
