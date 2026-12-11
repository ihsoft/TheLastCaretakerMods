# HelloMacro — example extension for More Macros

**HelloMacro is a test mod for demonstration only.** It shows developers how
to add a macro from a separate mod. You can use [More Macros](../MoreMacros/README.md)
and Fill Tasks without installing this example.

To try the example, install DML, More Macros and HelloMacro,
choose **Inventory → Hello World**, set **Bind** to **Macro input** and pick
a free slot. Press its key during gameplay to see a **Hello World** HUD card.

The [Unreal Editor tutorial](https://github.com/ihsoft/TheLastCaretakerMods/wiki/Adding-a-macro-with-More-Macros) covers editing the example and packaging it with Unreal tools and retoc. For a configured repository checkout, use the [Python build guide](BUILD.md).

The [example Blueprint](ARCHITECTURE.md#the-helloworld-component) inherits
`BP_MacroAction`. Its only graph overrides **ExecuteMacro** and calls
**Show Result**. More Macros registers it using **Class Defaults → Definition**.
The extension needs no separate DML actor or native runtime module.
