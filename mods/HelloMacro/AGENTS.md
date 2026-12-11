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

## Quick path from the working example

1. **Prepare an editor copy.** Use the repository build's `UPluginMod.copy_project()` with the same `editor_assets` as [the producer](build_hello_macro.py). The project declares its Voyage editor module in `Project/EditorSupport.json`. Prepare declared dependencies before opening the copy in Unreal.
2. **Define the picker entry.** Model `/Game/Data/Assets/Macros/DA_Macro_<Action>`
   on [DA_Macro_HelloWorld](Project/Content/Data/Assets/Macros/DA_Macro_HelloWorld.uasset).
   Set the display name, archetype, base `VoyageMacroAction` and a
   [distinct icon texture](Project/Content/Mods/HelloMacro/T_HelloWorld.uasset).
   The host looks up components by icon asset identity.
3. **Implement the action.** Export [BP_HelloWorld](Project/Content/Mods/MoreMacros/Actions/HelloMacro/BP_HelloWorld.uasset)
   as a template. Keep parent `/Game/Mods/MoreMacros/BP_MacroAction.BP_MacroAction_C`
   and place the child at `/Game/Mods/MoreMacros/Actions/<YourMod>/BP_<Action>`.
   Set the inherited `defaults.Definition` to the new VoyageItemMacro asset.
   Preserve the parent function reference on the `ExecuteMacro` override.
   Call `ShowResult(Heading, Message)` on Self. The host registers each child
   and handles input without any BeginPlay graph in the child.
4. **Package the catalogue.** Follow the [content descriptor](Build/HelloMacroCatalogue.uplugin)
   and the project's three owned assets.
   Give the plugin a unique name and match its registry directory to that name.
   Check each unique `Macro:DA_Macro_<Action>` ID and Blueprint `GeneratedClass`
   tag. An action-only extension needs no DML ModActor.
5. **[Build, install and test](BUILD.md).** Restart the game, choose the action,
   bind a free slot and check the result alongside Fill Tasks. If the action
   is absent, check the descriptor and primary ID first. If visible but idle,
   check the component path, parent, Definition, icon and ExecuteMacro override.
