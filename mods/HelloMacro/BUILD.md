# Build the HelloMacro example

Configure the engine and game paths in [Voyage Tools](../../tools/release-build.md#python-builds). From the repository root run

```powershell
python -B mods/HelloMacro/build_hello_macro.py
```

Use the returned `releaseManifestPath` after closing the game. For an uncommitted candidate run

```powershell
python -B -m tools.voyage_tools.install --release-manifest "<releaseManifestPath>" --allow-dirty-source
```

Install DML and More Macros, load a world, select **Inventory → Hello World**, bind a free slot and press it on foot. Check the HUD message and try Fill Tasks on its own slot.
