# BoatHUDTotalResources architecture

`BP_VoyageHUD.CharacterWidgetClasses` selects
`/Game/UI/Game/HUD/BP_VoyageIngameBoatHud.BP_VoyageIngameBoatHud_C` for
`VoyageBoatPawn`. The [project](Project/Voyage.uproject) keeps our child at
that exact identity. The game loads it through the existing reference.

The [producer](build_boat_hud_total_resources.py) declares the
[cooked parent](../../tools/voyage_tools/docs/release-build.md#inheriting-a-cooked-game-blueprint)
`/Game/Mods/Boat/BP_VoyageIngameBoatHud_O.BP_VoyageIngameBoatHud_O_C`.
This is the original HUD derived from `VoyageInGameBoatWidget`. The editor
and game use the same parent. Distinct Blueprint names keep the child's
generated event function from overriding the parent's final
`ExecuteUbergraph_BP_VoyageIngameBoatHud_O` function in UE 5.8.
Only the child and the two value widgets need cooking.

## Runtime architecture

The stock Boat HUD remains the lifecycle and layout owner. A narrow child at
the stock package path collapses only the native-updated fuel and battery text
and inserts separate text leaves in their existing parent panels. Repeating
aggregation runs only on those leaves, whose direct parent is engine
`UUserWidget`.

Each leaf obtains the possessed Boat's `VoyageModuleComponent`, enumerates
modules in the same grid through `VoyageModuleSubsystem`, and sums its explicit
resource: Diesel or Electricity. The electricity amount is displayed as one
decimal kWh. Each generated leaf copies the corresponding stock text's font,
color, and text-transform policy before it is inserted.

This composition avoids adding Tick state to the unversioned inherited Voyage
HUD child. Shared cooked-asset contracts are documented separately in
[`../../docs/voyage-cooked-asset-toolchain-knowledge.md`](../../docs/voyage-cooked-asset-toolchain-knowledge.md).

See [game-derived sources](GAME_DERIVED_SOURCES.md) for stock identities and
[mod rules](MOD-RULES.md) for the visual and resource checks.
