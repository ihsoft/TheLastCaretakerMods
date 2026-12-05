# More Macros

More Macros adds actions to the game's macro editor.

## Fill Tasks

In the macro editor, choose **Inventory → Fill Tasks**, set **Bind** to
**Macro input**, and pick a slot. Press that slot's key on foot to collect
missing materials from nearby inventories into your backpack.

Fill Tasks adds up materials across tracked repairs and item tasks, including
recipe ingredients, and accounts for what you already carry. A HUD card shows
the result.

```powershell
python -B mods/MoreMacros/build_more_macros.py --allow-dirty-source
```

See [Build and installation](BUILD.md) for the package and installer.
