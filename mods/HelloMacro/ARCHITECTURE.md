# HelloMacro example walkthrough

HelloMacro adds one Inventory action to [More Macros](../MoreMacros/ARCHITECTURE.md).
The player verified that Hello World and Fill Tasks work together in Voyage.

## Three assets

| Unreal package | Purpose |
| --- | --- |
| `/Game/Data/Assets/Macros/DA_Macro_HelloWorld` | A `VoyageItemMacro` with name `Hello World`, archetype `Inventory`, action class `VoyageMacroAction` and the example's icon. |
| `/Game/Mods/HelloMacro/T_HelloWorld` | The unique texture used to identify this action when a slot is pressed. |
| `/Game/Mods/MoreMacros/Actions/HelloMacro/BP_HelloWorld` | An ActorComponent Blueprint that More Macros discovers and adds to its actor. |

## Two graphs in BP_HelloWorld

1. **EventGraph** runs on BeginPlay. Get the component owner, cast it to
   `BP_MacroCore` and call `RegisterAction(DA_Macro_HelloWorld, Self, "HelloWorld")`.
   The last argument is the exact function name. The display name can contain spaces.
2. **HelloWorld** takes no arguments and returns no value. It calls
   `ShowMacroResult("HelloMacro", "Hello World")` on the owner. The host
   displays the card on the next frame.

## Adapting the example

Choose a unique plugin name, primary asset ID, icon asset and component path.
Use a subfolder of `/Game/Mods/MoreMacros/Actions/` for your action components.
Update the definition, handler string and package list together. Sharing an
icon asset makes two actions compete for the same handler entry.

The [build script](Build-HelloMacro.ps1) packages the extension's own registry
and checks its primary ID and generated class. Keep the content plugin enabled.
Loading the definition by path alone left Hello World absent from the game's
action picker in the in-game test.
