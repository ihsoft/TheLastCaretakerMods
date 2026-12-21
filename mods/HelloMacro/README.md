# HelloMacro — example extension for More Macros

**HelloMacro is a test mod for demonstration only.** It shows developers how
to add a macro from a separate mod. You can use [More Macros](../MoreMacros/README.md)
and Fill Tasks without installing this example.

To try the example, install More Macros V2 and HelloMacro,
choose **Inventory → Hello World**, set **Bind** to **Macro input** and pick
a free slot. Press its key during gameplay to see a **Hello World** HUD card.

The [Unreal Editor tutorial](https://github.com/ihsoft/TheLastCaretakerMods/wiki/Adding-a-macro-with-More-Macros)
shows how to edit the example and package it manually. In a configured
repository checkout, follow the [Python build guide](BUILD.md). The producer
packages the mod with UnrealPak.

The [example Blueprint](ARCHITECTURE.md#the-helloworld-component) inherits
`BP_MacroAction`. Its only graph overrides **ExecuteMacro** and calls
**Show Result**. More Macros matches `DA_Macro_HelloWorld` to
`BP_HelloWorld_C` when you press the assigned key.

Build from the repository root with the configured Python interpreter.

```powershell
python -B mods/HelloMacro/build_hello_macro.py
```
