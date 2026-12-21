# HelloMacro example walkthrough

HelloMacro adds one Inventory action to [More Macros](../MoreMacros/ARCHITECTURE.md).
Hello World runs alongside the host's actions as a `BP_MacroAction` child.

## Editor and game dependencies

The [producer](build_hello_macro.py) builds a standalone content plugin.
The [local selection](Project/EditorSupport/Declarations.json) supplies
[generated classes](../../tools/voyage_tools/docs/release-build.md#editor-declarations-for-blueprint-graphs).
The [editor module](Project/EditorSupport/Source/Voyage/RuntimeContracts.h)
uses the [shared primary asset base](../../tools/voyage_tools/docs/release-build.md#voyage-primary-assets).
`VoyageItemMacro` defaults to `Macro`. The object name supplies the rest of
`Macro:DA_Macro_HelloWorld`, independently of the display text `Hello World`.

The project keeps a `BP_MacroAction` stand-in at the host's runtime path.
The stand-in stays out of the three shipped packages and their registry.
More Macros supplies the parent and the game supplies the native classes at runtime.

## Three assets

| Unreal package | Purpose |
| --- | --- |
| `/Game/Data/Assets/Macros/DA_Macro_HelloWorld` | A `VoyageItemMacro` with name `Hello World`, archetype `Inventory`, action class `VoyageMacroAction` and the example's icon. |
| `/Game/Mods/HelloMacro/T_HelloWorld` | The icon for the macro editor and HUD. |
| `/Game/Mods/MoreMacros/Actions/HelloMacro/BP_HelloWorld` | A child of `BP_MacroAction` attached to the player controller for one invocation. |

## The HelloWorld component

**Class Defaults → Definition** points to `DA_Macro_HelloWorld`. On a
slot press the host derives `BP_HelloWorld_C` from the assigned primary ID.
The component has one graph. Its parameterless `ExecuteMacro` override calls
the inherited `ShowResult("HelloMacro", "Hello World")` on Self. The base
class updates the HUD on the next frame and destroys the component.

## Adapting the example

Use `UPluginMod.copy_project()` with the [example project](Project/Voyage.uproject)
for a [working copy](../../tools/voyage_tools/docs/release-build.md#project-copies-and-editor-checks).
Keep the saved parent stand-in and its override reference. Match the registry
directory name to the plugin name in the [descriptor](Build/HelloMacroCatalogue.uplugin).
Keep the definition under `/Game/Data/Assets/Macros/`.

Choose a unique plugin name and follow the [host's extension contract](../MoreMacros/ARCHITECTURE.md#extension-contract).
Use a subfolder of `/Game/Mods/MoreMacros/Actions/` for your action components.
Update the component's Definition, the data asset's Icon and the owned assets
together. Keep the `ExecuteMacro` override name. The data asset's Action Class
stays `VoyageMacroAction` even though the component inherits `BP_MacroAction`.

Keep the extension's content plugin enabled. The [action picker](../../docs/voyage-macros-knowledge.md#getting-an-action-into-the-picker)
needs the primary ID from the extension's registry even when the definition
can already load by path.

## Discovery checks

With More Macros and HelloMacro installed, choose **Inventory → Hello World**
and bind a free slot. On foot, press the key twice and check the HUD result
on each press. Try Fill Tasks on its own slot.

For a missing picker entry, check the descriptor and primary ID. If selecting
the action works but pressing the key does nothing, check the component name,
path, parent and `ExecuteMacro` override. The second press exercises discovery
after the class has loaded.
