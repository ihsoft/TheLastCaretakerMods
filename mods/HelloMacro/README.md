# HelloMacro — example extension for More Macros

**HelloMacro is a test mod for demonstration only.** It shows developers how
to add a macro from a separate mod. You can use [More Macros](../MoreMacros/README.md)
and Fill Tasks without installing this example.

To try the example, install both mods,
choose **Inventory → Hello World**, set **Bind** to **Macro input** and pick
a free slot. Press its key during gameplay to see a **Hello World** HUD card.

Start with the [two Blueprint graphs and their assets](ARCHITECTURE.md).
The example uses the host's input handling and HUD. It needs no separate
DML actor or native runtime module.

From the repository root, run `python -B tools/run_powershell.py mods/HelloMacro/Build-HelloMacro.ps1 -AllowDirtySource`.
See [Build and test](BUILD.md) for dependencies and the in-game check.
