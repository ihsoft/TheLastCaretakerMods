# HelloMacro — create a More Macros action

Start with the [repository index](../../AGENTS.md) and the
[example walkthrough](ARCHITECTURE.md). For a [new mod](../../docs/new-mod-rule.md)
create a separate project. For an existing mod use its project and producer.
Keep HelloMacro and [More Macros](../MoreMacros/ARCHITECTURE.md) unchanged
when implementing an external action.

## Quick path from the working example

1. **Prepare the editor copy.** Follow the `$sdk` and `$inputs` block in
   [Build-HelloMacro.ps1](Build-HelloMacro.ps1) before using
   [BlueprintText](../../tools/blueprint-workspace.md). The disposable copy
   needs the Voyage editor declarations, input placeholders and `BP_MacroCore`.
   Exclude those dependencies from the extension's package list.
2. **Define the picker entry.** Model `/Game/Data/Assets/Macros/DA_Macro_<Action>`
   on [DA_Macro_HelloWorld](Project/Content/Data/Assets/Macros/DA_Macro_HelloWorld.uasset).
   Set the display name, archetype, base `VoyageMacroAction` and a
   [distinct icon texture](Project/Content/Mods/HelloMacro/T_HelloWorld.uasset).
   The host looks up handlers by icon asset identity.
3. **Implement the action.** Export [BP_HelloWorld](Project/Content/Mods/MoreMacros/Actions/HelloMacro/BP_HelloWorld.uasset)
   to inspect its two graphs. Put your ActorComponent at
   `/Game/Mods/MoreMacros/Actions/<YourMod>/BP_<Action>`. In BeginPlay cast
   the owner to `BP_MacroCore` and call `RegisterAction(Definition, Self, "HandlerName")`.
   Match the string to a parameterless function with no return value on Self.
   Put the work there and call the owner's `ShowMacroResult(Heading, Message)`
   for feedback. The host handles keys, discovery and the one-frame HUD delay.
4. **Package the catalogue.** Follow the [content descriptor](Build/HelloMacroCatalogue.uplugin)
   and the producer's `$packages`, registry readback and `$mount` sections.
   Give the plugin a unique name and match its registry directory to that name.
   Check each unique `Macro:DA_Macro_<Action>` ID and Blueprint `GeneratedClass`
   tag. An action-only extension needs no DML ModActor.
5. **[Build, install and test](BUILD.md).** Restart the game, choose the action,
   bind a free slot and check the result alongside Fill Tasks. If the action
   is absent, check the descriptor and primary ID first. If visible but idle,
   check the component path, icon, receiver and handler name.
