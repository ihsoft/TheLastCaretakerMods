# HelloMacro example walkthrough

HelloMacro adds one Inventory action to [More Macros](../MoreMacros/ARCHITECTURE.md).
Hello World runs alongside the host's actions as a `BP_MacroAction` child.

## Editor and game dependencies

The [producer](build_hello_macro.py) builds a standalone content plugin.
The [editor module](Project/EditorSupport/Source/Voyage/MacroContracts.h)
uses the [shared primary asset base](../../tools/release-build.md#voyage-primary-assets).
`VoyageItemMacro` defaults to `Macro`. The object name supplies the rest of
`Macro:DA_Macro_HelloWorld`, independently of the display text `Hello World`.

The project keeps a `BP_MacroAction` stand-in at the host's runtime path.
The stand-in stays out of the three shipped packages and their registry.
More Macros supplies the parent and the game supplies the native classes at runtime.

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

Keep the extension's content plugin enabled. The [action picker](../../docs/voyage-macros-knowledge.md#getting-an-action-into-the-picker)
needs the primary ID from the extension's registry even when the definition
can already load by path.
