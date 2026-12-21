# BoatHUDTotalResources rules

These rules apply to the loader-free BoatHUDTotalResources mod in this directory.
Repository rules in `../../AGENTS.md` also apply.

- Keep the relocated cooked HUD pair and `StockAssets.json` together in the
  maintained project. Keep the child at the game's HUD path. Recheck the
  [stock contracts](GAME_DERIVED_SOURCES.md) when the game changes the HUD,
  its native ancestors or its resource identities.
- Do not add Tick to the inherited Boat HUD child: incomplete ancestor mirrors
  can break Shipping deserialization. A one-shot text write also cannot replace
  the stock updater. Keep repeating aggregation in the separate widget with a
  direct `UUserWidget::Tick`. It obtains the possessed Boat's
  `VoyageModuleComponent`, asks `VoyageModuleSubsystem` for modules in the same
  grid, and sums only `GetResourceAmount(EModuleResourceType::Diesel)`.
- `PetrolTB` is only the stock widget-property name. Any later resource query
  must use `EModuleResourceType::Diesel`; petrol must never be included.
- `BatteryTB` is likewise only the stock electricity field. Its replacement
  must use `EModuleResourceType::Electricity`, convert the base amount to one
  decimal kWh, and must not alter local socket scan text.
- When accepting a new game build, compare the [generated enum](Project/EditorSupport/Source/Voyage/RuntimeContracts.h)
  with the reviewed mappings for `EModuleResourceType`. The widgets rely on
  Electricity at `0` and Diesel at `16`. Petrol is `1`. Verify the displayed
  totals in game.
- Replacement text must copy the corresponding stock field's font, color, and
  text-transform policy during `PreConstruct`. Do not rely on UMG's default
  Roboto Bold/white style; it is visibly different from the stock HUD.
- Use the [shared Rust reader](../../tools/voyage_tools/docs/release-build.md#inheriting-a-cooked-game-blueprint)
  to refresh the cooked parent. The producer packages it with UnrealPak. Older readers
  misread `FObjectImport.PackageName` in filtered cooked packages.
- Never install or remove the mod while Voyage is running. Keep its unique
  container name so removal is exact and does not touch another mod.
- A successful build, cook, container verification, or load is not UI
  validation. Before a release checkpoint, verify both independently known
  resource totals and visual parity after loading a save and after leaving and
  re-entering the Boat whenever behavior changes. An identity-only rename still
  requires at least one real-save load before its checkpoint.
