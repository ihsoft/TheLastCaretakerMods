# More Macros

More Macros adds actions to the game's macro editor.

## Fill Tasks

In the macro editor, choose **Inventory → Fill Tasks**, set **Bind** to
**Macro input**, and pick a slot. Press that slot's key on foot to collect
missing materials from nearby inventories into your backpack.

Fill Tasks adds up materials across tracked repairs and item tasks, including
tasks hidden from the HUD. It collects the immediate ingredients of recipes
and accounts for what you already carry. Each use refreshes the task counts
on the HUD. A separate card shows how much you collected and how much
you still need.

## Harvest Pears

Choose **Inventory → Harvest Pears** and assign a macro input slot. Press its
key to put ripe pears from trees within 20 m into your backpack. The HUD shows
the number picked and the number of pear trees checked in range.

## Building

```powershell
python -B mods/MoreMacros/build_more_macros.py
```

See [Build and installation](BUILD.md) for the package and installer.

## Adding actions

Follow the [Unreal Editor tutorial](https://github.com/ihsoft/TheLastCaretakerMods/wiki/Adding-a-macro-with-More-Macros)
to build a separate mod using [HelloMacro](../HelloMacro/README.md), an editable example.
Create a child of `BP_MacroAction`, set **Class Defaults → Definition** and
override **ExecuteMacro**. Use **Show Result** for HUD feedback. More Macros
registers the component and handles slot bindings. Players can
use your extension without installing HelloMacro.
