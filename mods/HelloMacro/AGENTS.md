# HelloMacro — isolated More Macros example

HelloMacro is an illustrative test mod, not a release or publication target.
Read further only when editing or testing this example, or deliberately using
it as a template for a new action. For work on More Macros itself, start with
[its own index](../MoreMacros/AGENTS.md).

Start with the [repository index](../../AGENTS.md) and the
[example walkthrough](ARCHITECTURE.md). For a [new mod](../../docs/new-mod-rule.md)
create a separate project. For an existing mod use its project and producer.
Keep HelloMacro and [More Macros](../MoreMacros/ARCHITECTURE.md) unchanged
when implementing an external action.
Use the [producer](build_hello_macro.py) for this example.
The [changelog](CHANGELOG.md) belongs to the example alone.

## Quick path from the working example

1. **Prepare an editor copy.** Use `UPluginMod.copy_project()` with the [producer's project](build_hello_macro.py). Keep the saved parent stand-in in the copy. Prepare the editor support declared in `Project/EditorSupport.json` before opening Unreal.
2. **Define the picker entry.** Model `/Game/Data/Assets/Macros/DA_Macro_<Action>`
   on [DA_Macro_HelloWorld](Project/Content/Data/Assets/Macros/DA_Macro_HelloWorld.uasset).
   Set the display name, archetype, base `VoyageMacroAction` and a
   [picker icon](Project/Content/Mods/HelloMacro/T_HelloWorld.uasset).
   Choose a unique action name under the [host's naming and lifecycle contract](../MoreMacros/ARCHITECTURE.md#extension-contract).
3. **Implement the action.** Export [BP_HelloWorld](Project/Content/Mods/MoreMacros/Actions/HelloMacro/BP_HelloWorld.uasset)
   as a template. Keep parent `/Game/Mods/MoreMacros/BP_MacroAction.BP_MacroAction_C`
   and place the child at `/Game/Mods/MoreMacros/Actions/<YourMod>/BP_<Action>`.
   Set the inherited `defaults.Definition` to the new VoyageItemMacro asset.
   Preserve the parent function reference on the `ExecuteMacro` override.
   Finish by calling `ShowResult(Heading, Message)` on Self. The host
   creates a component per press. No BeginPlay graph is needed.
4. **Package the catalogue.** Follow the [content descriptor](Build/HelloMacroCatalogue.uplugin)
   and the project's three owned assets.
   Give the plugin a unique name and match its registry directory to that name.
   Check the `Macro:DA_Macro_<Action>` ID and the generated class registry
   name `BP_<Action>_C`. An action-only extension needs no loader.
5. **[Build, install and test](BUILD.md).** Restart the game, choose the action,
   bind a free slot and check the result alongside Fill Tasks. If the action
   is absent, check the descriptor and primary ID first. If visible but idle,
   check the component name, path, parent and ExecuteMacro override. Press
   again to verify discovery after the class has loaded.
