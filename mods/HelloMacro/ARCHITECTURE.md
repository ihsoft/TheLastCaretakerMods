# HelloMacro example walkthrough

HelloMacro adds one Inventory action to [More Macros](../MoreMacros/ARCHITECTURE.md).
The player verified that the repository-built Hello World and Fill Tasks
work together as `BP_MacroAction` children in Voyage.

## Editor and game dependencies

The [producer](build_hello_macro.py) builds a standalone content plugin with the shared Python API. Its disposable project imports the host's BP_MacroAction at its runtime package path. Project/EditorSupport.json references the host's Voyage module for Unreal Editor. The extension ships its three owned packages and their registry. More Macros supplies the parent and the game supplies the native classes at runtime.

## Three assets

| Unreal package | Purpose |
| --- | --- |
| `/Game/Data/Assets/Macros/DA_Macro_HelloWorld` | A `VoyageItemMacro` with name `Hello World`, archetype `Inventory`, action class `VoyageMacroAction` and the example's icon. |
| `/Game/Mods/HelloMacro/T_HelloWorld` | The unique texture used to identify this action when a slot is pressed. |
| `/Game/Mods/MoreMacros/Actions/HelloMacro/BP_HelloWorld` | A child of `BP_MacroAction` that More Macros discovers and adds to its actor. |

## The HelloWorld component

**Class Defaults → Definition** points to `DA_Macro_HelloWorld`. The host
reads this reference after attaching the component and indexes it by icon.
The component has one graph. Its parameterless `ExecuteMacro` override calls
the inherited `ShowResult("HelloMacro", "Hello World")` on Self. The base
class handles the one-frame HUD delay. No BeginPlay graph is needed.

## Adapting the example

Choose a unique plugin name, primary asset ID, icon asset and component path.
Use a subfolder of `/Game/Mods/MoreMacros/Actions/` for your action components.
Update the component's Definition, the data asset's Icon and the owned assets
together. Keep the `ExecuteMacro` override name. The data asset's Action Class
stays `VoyageMacroAction` even though the component inherits `BP_MacroAction`.

The [build script](build_hello_macro.py) packages the extension's own registry
and verifies its package inventory. Keep the content plugin enabled.
Loading the definition by path alone left Hello World absent from the game's
action picker in the in-game test.
