# Railgun architecture

Railgun is an additive, single-player weapon mod. The persistent module owns the
physical gun and ammunition; a separate vehicle pawn owns station control.

| Asset below `/Game/Mods/Railgun/` | Responsibility |
| --- | --- |
| `Module/BP_Module_Railgun` | Persistent shell, magazine interactions and ammunition transfer, native inventory, model components and station initialization. |
| `Station/BP_RailgunOperator` | Possession, aim, ADS, energy demand/debit, reload, firing and HUD notifications. |
| `Station/WBP_RailgunHUD` | Action hints, range/name, charge and ammunition presentation. |
| `Station/BP_RailgunTestShot` | Projectile movement, blocking-hit attack and water-crossing detection. |
| `Station/BP_RailgunTransientVfx` / `Station/BP_RailgunWaterWakeController` | Independently lived impact/fountain effects and bounded water wake. |
| `Fabricator/AmmoCassette/BP_RailgunAmmoCassette` | Native pickup carrier and composite cassette model. |
| `Inputs/BP_RailgunADSServiceEquipment` | Native equipment class with authored ADS interpolation defaults. |
| `Settings/BP_IniFileParser` | Mod-owned copy of the shared INI parser. |

The cassette and ADS equipment have no authored graphs. Their parents,
components, defaults and referenced class identities remain required. The
operator's Construction Script assigns its two input contexts.

The operator's EventGraph dispatches input, possession, tick and lifetime events
to named local stages. Those stages keep entry/exit camera ownership, ADS mode,
aim tracking, the shot transaction, recoil and resource teardown separate.
`ApplyRailgunAimToShell` owns the repeated yaw/pitch component updates; its callers
retain their original tick, input and recoil ordering. Input remains on the
possessed pawn with its native contexts, rather than in another Actor whose
lifetime would need to track possession.

The shell coordinates input-context preparation and station creation through
local stages. The HUD owns its display caches and shares its status selection
through `RefreshRailgunHudStatus`; charge, range and magazine presentation remain
widget responsibilities. These owner-stateful operations are local functions,
not a shared stateless library. Projectile initialization, travel and hit handling
stay with the projectile. Its water-crossing search keeps loop-carried local state
and early exits together; the larger search body is a deliberate boundary, not a
template for unrelated logic in one graph.

See [resources](RESOURCES.md) for model replacement, images, audio and translations.
Native API observations below are bounded to the inspected UE 5.8 contracts; the current
accepted source-build pin is [game-build.json](game-build.json).

## Stock aiming and input integration boundaries

The maintained character context retains Primary Action, ADS, Reload and both
look axes; the vehicle context retains Exit Vehicle. Mapping entries preserve
stock action identities and device settings. Empty mapping-profile overrides and
no alternate `SwitchGamepadMappingContext` are required by the current filter.
On foot, the shell's [magazine interaction](#magazine-inventory) offers the
character's stock actions for opening the inventory, entering the gun and quick
reload. The possessed station uses its own contexts.

Two native input-controls components own those contexts. The gameplay controller
refreshes both on device changes. One stock hint widget renders the complete
provided-action list. Keep the editor write exception for
`VoyageDynamicPlayerInputWidget.ContextAsset`. The HUD assigns the prepared
live character context to the hint widget so the stock renderer can resolve
the actual control bindings. See [Voyage input integration](../../docs/voyage-input-integration-knowledge.md).

The station holster has one hidden bar slot at index 0. Both the holster slot
and the station's hand-equipment item use `Primary`. On entry, the operator
adds one sight item if the slot is empty and selects slot 0. On subsequent
occupied-station updates, the operator reads the active slot actor and marks
the sight ready when it resolves to `BP_RailgunADSServiceEquipment`.
An ADS click toggles `SetInterpState(ADS)` only while that same actor is active.
The camera follows `HasInterpState(ADS)`. Native interpolation
supplies the amount consumed by `CalculateCameraMovementValue`. On exit, the
operator resets ADS and removes the sight item from its own slot. See the
[native equipment contract](../../docs/voyage-input-integration-knowledge.md#native-equipment-state-for-ads)
for the camera and attachment requirements.

Processed look X is added to yaw and Y is subtracted from direct rotator pitch
before clamping in both eye and scope modes. This coordinate conversion does not
replace the game's inversion setting. Controller hardware and exhaustive
remapping remain separate validation boundaries.

## Settings parser

The operator uses its own `/Game/Mods/Railgun/Settings/BP_IniFileParser`,
imported from the shared [flat INI parser
library](../../tools/BlueprintText/Library/IniFileParser/AGENTS.md). There is no
external parser mod or runtime DLL dependency. `ReloadRailgunSettings`
constructs a fresh parser with the operator as Outer, retains it in transient
`RailgunIniParser`, and calls `Load` with `ProjectContentDir() +
"Paks/Railgun.ini"`. BeginPlay and confirmed station entry invoke this function;
there is no file polling.

Each setting is assigned once through `GetDouble`, using its schema fallback and
inclusive bounds. Parsing remains Float64. A missing file/key, invalid number or
out-of-range value uses the fallback without clamping or retaining the previous
snapshot's value. Exact key case, comments and duplicate-key behavior follow the
shared library's grammar. The operator contains no local line or number parser.

`Assets/Railgun.ini` owns distributed values and formatting;
`Settings/Railgun.settings.json` owns runtime bindings, fallbacks and bounds.
When adding a setting, update both files, its operator member, shared-parser
getter and consuming behavior. Keep getter defaults and bounds consistent
with the schema. Fixed presentation values belong with their audio or HUD
owner. See the [shared settings recipe](../../docs/runtime-configuration-patterns-knowledge.md)
for parser integration.

When changing the loader, test an override, a boundary value and a missing
key in game. Re-enter the station after editing the INI and check its consumer.
For ammunition cards, verify the cooked fields and compiled assignment receiver
against the [ammunition contract](#authored-ammunition-contract). Check live
reload in both the fabrication and local construction menus.

## Runtime contracts

### Station, model and possession

- The built shell is a `VoyageModuleActor` with tagged model components,
  placement collision, dynamic collision and one electric socket. The socket
  explicitly serializes `bAutoInitialize=false` and uses manual port
  configuration, retaining native `OwningModule=None` and `bStandalone=false`
  defaults.
- The actor is `/Game/Mods/Railgun/Module/BP_Module_Railgun`. The shell owns an
  idempotent `InitializeRailgunStation` function and a transient direct station
  reference. `ReceiveBeginPlay` and the exact inherited persistent post-load
  event each schedule one next-tick initialization attempt. Initialization
  requires a valid model root tagged `Railgun.Model.Root` and the owned entry
  component, but deliberately does not require the shell to have an external
  parent. The created station attaches to the shell's tagged root. Its
  `RailgunEntryQuery` remains attached to the station interaction component and
  receives the entry reference's transform and extent with collision disabled. The
  component tagged `Railgun.Model.Root` is the shell's scene root
  and station anchor; no additional mount collider is needed. Physical collision
  remains on `Foundation_BottomPlate`, and the
  dynamic-collision component retains auto-weld. An enclosing mount collider
  interferes with the attached power cable. Initialization uses no polling,
  retry or global discovery fallback. Because native fabrication helpers could
  still create a transient shell, preview open/cancel behavior remains an
  explicit runtime-test boundary along with a fresh build and save/load.
- The shell's magazine query blocks the `Interact` trace for all three on-foot
  actions. Native pointer acquisition determines their reach. The shell offers
  entry when the station's `CanEnterFromWorld` accepts the character and walking
  state. The station checks eligibility again in `RailgunEnterFromAction` before
  taking control.
- Operator control uses a dedicated child of the common Voyage vehicle pawn.
  The station owns possession, exit, camera, input contexts and the seated HUD
  and action hints. The physical weapon remains stationary.
  `BP_RailgunOperator` stores `ExitComponentTag=HC21OperatorPoint` in its
  class defaults. Station initialization tags the live root component with
  the same name. Keep the default and component tag paired.
- Station entry and exit follow the exact inherited Pawn possession events. Each
  transition schedules one next-tick continuation so Voyage's native possession
  and camera work completes first. Repeated events at the same callsite coalesce
  behind pending-state guards; there is no lifecycle timer or polling fallback.
  Actual entry reloads `Railgun.ini`, refreshes the cached energy state,
  restores canonical wide-mode camera/FOV/input state, notifies the bound HUD
  after that reset, and acquires the dedicated camera. Actual exit restores the
  previous view only when the station still owns the current view target.
- The saved project component hierarchy determines ownership and transforms;
  node names identify roles but do not imply parentage. Model replacement and
  GLB preview follow [model authoring](RESOURCES.md#model).
- [Model bindings](#model-bindings) are authored component tags, references and
  graph connections in the project. Bind those roles rather than incidental
  Blender object order or decorative node names. Model revisions may change
  topology, materials and local offsets when those roles remain valid; the
  corresponding maintained project assets must be updated before building.
- Wide view is character-eye view. Scope view uses the barrel sight, optical
  mask, reticle and reduced sensitivity. The weapon aligns toward the character
  view target before scoped aiming.
- The station resolves the character's `FirstPersonCamera` once on each
  confirmed entry and resolves the model yaw/pitch roles once when the shell is
  bound. Tick, input, recoil and parallax convergence use transient owned
  references with validity and owner-identity guards; they never rediscover
  those components. Arbitrary replacement of camera or model components between
  the corresponding entry/shell lifecycle events is unsupported and does not
  trigger a polling fallback.
- The station binds the concrete shell owner's `OnEndPlay` delegate. Shell
  destruction or removal from the world immediately blocks acquisition and
  collision. An unoccupied station finalizes teardown directly; an occupied
  station requests Voyage's native exit and lets the resulting
  `ReceiveUnpossessed` continuation finalize it. Finalization is idempotent and
  refuses to destroy a player-controlled pawn or any pawn that still has a
  controller. World transition, editor shutdown and process quit rely on normal
  world teardown. Station EndPlay removes the shell delegate binding.

### Model bindings

`BP_Module_Railgun` owns the saved component hierarchy and its connections to
gameplay. The following is a lookup for changing that project, not another model
recipe. Exact transforms, extents and mesh assignments remain in the saved assets;
export their current state to a temporary BPT workspace for inspection.

| Role | Saved binding and purpose |
| --- | --- |
| Model root | `Railgun_Type_02`, tagged `Railgun.Model.Root`; shell root and station anchor. |
| Yaw and pitch | `YAW` and `PITCH`, tagged `Railgun.Model.Yaw` and `Railgun.Model.Pitch`; aiming pivots whose descendants follow their rotation. |
| Muzzle and sight | `Muzzle`, tagged `Railgun.Model.Muzzle` and `Railgun.Model.Sight`; projectile origin and scoped view reference. |
| Charge indicator | `ChargeIndicator`, tagged `Railgun.Model.ChargeIndicator`; charge presentation. |
| Station initialization | `RailgunEntryReference`, tagged `Railgun.Model.Entry`, supplies the station box's transform and extent. |
| On-foot interactions | `RailgunInventoryReference`, tagged `Railgun.Model.Inventory`, with the shared provider and query at `AmmoMagazine_6Slot`. |
| Power and placement | `ElectricalSocket_Reference` anchors the socket layout; `Foundation_BottomPlate` carries placement collision. Preserve the authored socket attachments and collision settings. |
| Ammunition visuals | Six `Slot_01_AmmoCassette` through `Slot_06_AmmoCassette` subtrees are bound by the shell's graphs; the pickup reuses their saved model resources as described under [ammunition](#authored-ammunition-contract). |

### Energy and supply

- Railgun settings use the game's displayed `kWh` scale. The HUD passes the
  raw charge to `VoyageLocalizationLibrary.GetModuleResourceDisplayUnitFormatted`
  with `InType=Electricity` and `bIsConsumption=false`. The game selects the unit and
  localizes the reading. One shot
  requires `RailgunFullChargeEnergyKWh * 1000` native units. Module demand is in W;
  the [shared unit
  contract](../../docs/gameplay-observations-knowledge.md#electricity-units)
  explains the game's display convention. `IdleConsumptionKW` is converted to W
  and requested from the network whether the module is full or charging. A
  separate elapsed-time timer continuously debits that amount from the stored
  resource, independent of socket and power state. Native network input
  replenishes the same store: full supply offsets idle debit, limited supply
  leaves the net deficit, and missing supply pays the full idle cost. Charging
  requests the same idle amount in addition to the separately derived net charge
  power, so changing idle consumption does not change `FullChargeTimeSeconds`
  while the requested input is available. Native ON and standby consumption
  remain zero so this explicit debit is the only idle-loss path. Zero and
  fractional idle rates are valid; fallback and range values are owned by the
  settings schema.
- The shell forwards the native destructible component's signed `OnHealthChanged`
  event to the station. Below `CriticalDamagePercent` damage, the desired
  storage limit is one shot plus the one-unit service allowance. At or above
  the threshold, `DamagedChargeLimitPercent` sets the limit as a percentage
  of one shot. A configured limit of 100% keeps the service allowance. At zero
  durability the battery has zero capacity.
- The station divides the desired limit by the remaining durability fraction
  (`GetEfficiency`) for both charging and idle demand. This compensates for
  the native capacity reduction while retaining the configured energy per shot.
  On a damage event, a positive charge within floating-point tolerance of the
  previous nominal capacity times the new durability is treated as clipped.
  If the new limit permits a shot, the station restores the missing balance.
  Other partial charges carry through, subject to the new ceiling. The station
  removes excess charge on a forced refresh. Binding, repair and settings
  reload can raise the ceiling without crediting energy.
- Station initialization resolves and caches the concrete module, binds the
  exact value, socket-connection and power-state delegates, and performs initial
  charge and supply snapshots. The value callback refreshes cached charge and
  switches `SetCustomConsumption` only when the charging versus idle mode
  changes. A socket-change notification can run before `HasSocketConnection`
  exposes the post-transition value. The guarded callback therefore records no
  authoritative supply state and coalesces one next-tick reconciliation for the
  same bound module; that reconciliation reads both supply getters after
  checking lifecycle, generation and object identity. The power callback
  consumes its exact `bHasPower` payload immediately. Re-entry settings reload
  forces one demand refresh and runtime-activity reconciliation. The desired
  demand mode is cached before the native setter; synchronous nested
  notifications are coalesced into one final non-forced read, which does not
  repeat the setter when the mode is unchanged. Rebinding first settles and
  stops the old module's idle-debit timer, invalidates pending supply
  reconciliation, removes old delegates and clears cached module, charge and
  supply state. A failed replacement cannot retain stale work. EndPlay performs
  the same timer and binding teardown.
- The station actor starts with Tick disabled and enables it only while the
  local station view is owned. Active optics/range work may remain per-frame
  while aiming. Idle debit is separate: positive cached charge and a positive
  idle rate start one looping active-only timer at one-third-second intervals.
  The timer is independent of cached supply state and never polls
  `HasSocketConnection` or `HasPower`; it integrates elapsed game time at the
  rate captured when the timer starts, advances its timestamp before native
  removal, and caps each debit by the live stored amount. Re-entrant value
  notifications therefore cannot debit the same interval. Rate change, rebind
  and teardown settle the final partial interval against the old module and old
  rate, then clear the handle. Empty and zero-rate stations own no debit timer;
  a native value callback restarts it after replenishment makes an empty store
  positive. Tick does not discover lifecycle or supply state, maintain demand or
  drain energy. Capacity, units, the fresh pre-shot balance check and exact shot
  debit remain independent of the idle-debit path. The extra one-unit service
  capacity absorbs the default one-third-second idle debit near full; unusually
  high configured idle rates may exceed that buffer and cause charging-mode
  transitions at the timer cadence.

### HUD and model indicators

- The HUD WidgetTree is `InvalidationBox -> Canvas ->` the exact stock
  `BP_DynamicPlayerInputHorizontalWidget_C` instance. The instance owns only the
  Railgun context, action-type filter and Canvas slot; it does not copy the
  stock widget's internal tree or create the outer hint widget at runtime. The
  stock class continues to own its internal action-row lifecycle. The project
  uses an empty editor-only Blueprint with the exact stock package/class
  identity so the owned HUD can serialize that external class reference. The
  stand-in is excluded from cooking and release packaging, allowing the game to
  resolve its unchanged stock implementation. Reusable action/label and
  stock-widget embedding contracts live in [the shared HUD
  patterns](../../docs/vehicle-and-hud-modding-patterns-knowledge.md#evidence-levels-for-actions-and-hints).
- The HUD resolves its exact owning station once from the owning player pawn in
  widget construction. It first identity-safely unregisters any prior station,
  stores reciprocal transient widget/station references, then takes initial
  charge, ammunition and view-mode snapshots. Missing or wrong ownership
  stops that binding path without retry, timer or actor discovery. Widget
  destruction clears the station reference only when it still points to that
  exact widget; station teardown also clears its HUD reference.
- Charge refresh follows the station's existing energy event path. The module's
  event-maintained ammunition synchronization notifies the station only after
  its cached count changes. Zoom changes switch the visible HUD elements.
  Notifications that precede widget construction are
  covered by the construction snapshot. Target name/range retain their per-frame
  optical trace. The hit component resolves through Voyage's shared destructible
  provider and `VoyageItemInterface.GetItemName`; the localized `FText` is
  published only when it changes. Unsupported hits use an empty name without
  exposing internal UObject identities, while misses and lifecycle reset publish
  the empty-name/`---` state. The HUD takes an unconditional initial range
  snapshot on construction and later calls `SetText` for those two widgets only
  when their `FText` changes. Widget Tick keeps only range presentation through
  the cached station reference. Status classification is event-driven from
  cached charge, socket and power fields and never calls the module resource or
  supply getters; the charging icon blinks through an authored looping UMG
  animation. Its animation identity/timing follows the [cooked UMG
  contract](../../docs/vehicle-and-hud-modding-patterns-knowledge.md#cooked-widget-animations).
- The HUD WidgetTree owns the fixed layout, font references and base opacity.
  Center-aligned, auto-sized Canvas slots place `OpticalTargetRange` at the
  small brackets (705/1049 of the mask height) and `DetectedSharkName` below
  them (330 units below center at 1080 high). Both follow the viewport height.
  The mask supplies its own aiming dot. Only wide view shows `RailgunWideCenter`.
- The model-authored charge-indicator render mesh keeps its project transform,
  ancestry, dimensions and UVs. The shell disables collision, overlap and shadow
  and tags it for runtime binding. Each station caches its mesh component,
  dynamic material instance, displayed mode and last written charge level.
  The station binds once to the concrete module's `OnModuleValueChanged`
  delegate and takes an initial snapshot. In normal operation the stock
  `MI_PogressBar_Basic_LED` material receives `ProgressLevel` when the ratio
  of stored Electricity to configured shot energy changes, clamped to 0–1.
  Critical damage selects `M_RailgunCriticalCharge`, whose emissive LED grid
  pulses red over 1.4 seconds of game time, independent of stored charge.
  Repair below the threshold restores the stock material and current level
  immediately. The HUD continues to report the actual charge in both modes.
  EndPlay removes the binding and clears the visual cache.
  Display-specific save/load and multiplayer remain separate validation
  boundaries.

### Ammunition and charge presentation

The wide-view HUD displays six persistent cartridge icons above the existing
charge text. Construction performs one guarded initial synchronization; later
module inventory events update the event-maintained cached count and notify the
bound station/HUD directly. The HUD does not enumerate or bind the inventory.
The rightmost N icons use opaque white and the remaining positions use the
radial's faint bar color, matching the physical magazine while empty slots
remain visible. At zero rounds, all six positions use a subtle red tint instead
of the ordinary faint color. Ammo colors do not inherit the dynamic charge-ring
color. The icon row and charge text form one centered block, and the existing
optics gate hides that whole block together with the charge radial. The charge
text and filled part of the radial ring use the same subtle red tint when the
energy module is valid and stored energy is below one shot. Shot-ready and
invalid-module states use opaque white; the radial background color is never
changed by this warning. Continuous idle debit can move a previously shot-ready
gun into the red incomplete-charge state whenever native network input does not
fully replenish the configured loss.

### Audio and recoil

- Shot audio is cooked as an owned `SoundWave` whose external class reference is
  the stock `/Game/Audio/Shares/SoundClasses/SC_SFX.SC_SFX`; the editor-only
  stand-in used to serialize that identity is excluded from cook and release.
  `SC_SFX` is parented to `SC_Master`, so native Master and SFX category volume
  processing remains intact. `ShotVolumePercent` scales shot volume; zero mutes
  it. Matching perceived loudness across stock submix processing and restoration
  of saved audio settings on startup are separate checks.
- A successful shot has two independent recoil paths. `CameraRecoilStrength`
  changes real station aim once per shot in a uniformly random yaw/pitch-plane
  direction, with a two-degree baseline and no return animation. Wide view
  updates eye aim before converging the weapon; scope view updates weapon aim
  directly. Existing yaw/pitch limits clamp the result, and neither path changes
  character or control rotation. Ship recoil walks at most 32 scene-component
  attachment parents from the real module root and applies one backward impulse
  to the first simulated primitive it finds. Both settings are bounded
  multipliers; zero disables the corresponding effect. Their defaults and bounds
  are owned by the settings schema.

## Editor dependencies

The [support plugin](Project/EditorSupport.json) preserves `/Script/Voyage`
identities. The [selection](Project/EditorSupport/Declarations.json) supplies
[generated declarations](../../tools/voyage_tools/docs/release-build.md#editor-declarations-for-blueprint-graphs).
Keep the default components, roots and stored fields used by authored assets.
Stock reference packages for classes, input actions and localization are
editor stand-ins. Compare affected class defaults and cooked overrides after
game updates.

## Primary assets and research

- The shell's `VoyageModuleComponent.ItemAsset` points to the mod-owned
  `/Game/Data/Assets/Modules/DA_Item_Module_RailgunCannonMk01`. Its complete
  state is maintained in the project; no stock item package is overridden.
- A tier-unlocked `Railgun` skill owns exactly two item references: the independent
  gun and the authored ammunition. The skill identity is
  `/Game/Data/Assets/Skill/Railgun/DA_Skill_Railgun`; its dedicated research
  icon is under `/Game/Mods/Railgun`.
- The PAK mounts the project's cooked registry at
  `Voyage/Mods/RailgunCatalogue/AssetRegistry.bin`. A loose content plugin
  descriptor enables it. Among all cooked records exactly three have primary
  IDs, the two items and the skill. The [shared editor base](../../tools/voyage_tools/docs/release-build.md#voyage-primary-assets)
  supplies their IDs. Use the registry produced by the shared content plugin builder.
  The input service's equipment under `/Game/Mods/Railgun/Inputs/` stays
  outside the scanned directories and has no primary ID.
  The game's own registry remains untouched.
- `VoyageSkill` defaults to `Skill` and `VoyageItemAmmo` defaults to `Item`.
  The skill can omit a serialized `Type` and still register as
  `Skill:DA_Skill_Railgun`. Keep it under `/Game/Data/Assets/Skill/` and
  the two items under `/Game/Data/Assets/`.
- Research unlocks both recipes. Neither recipe is available before research.

### Primary asset serialization

Use a `UPluginMod` [working copy](../../tools/voyage_tools/docs/release-build.md#project-copies-and-editor-checks)
for [DataAsset edits](../../tools/BlueprintText/docs/blueprint-workspace.md#edit-an-existing-dataasset).
The two items and skill use [tagged properties without a native version block](../../docs/voyage-cooked-asset-toolchain-knowledge.md#unversioned-headers-with-tagged-properties).
The gun's empty `Properties` map may be omitted. Keep the normal item serializer.
After changing an identity, resave the asset, verify the three primary IDs in
the cooked registry and check research and both recipes in game. For ammunition
serialization changes, check the carrier and dropped item as well.

## Authored ammunition contract

`/Game/Data/Assets/Ammo/DA_Ammo_Railgun_FullRod` is the stable identity of the
owned Railgun Kinetic Round item. Its complete state lives in the maintained
[`VoyageItemAmmo` DataAsset](Project/Content/Data/Assets/Ammo/DA_Ammo_Railgun_FullRod.uasset). Presentation,
recipe and balance values are edited in that asset.

The card reads the DataAsset's `WeaponData.Attack` through the culture-invariant
`DescriptionFooter` template `\n\n{AttackAsText()}`. The game formats localized
stat lines; the registry and translated description do not own those values.
The descriptor mirrors the projectile's physical damage type, speed cap and
impact radii described under [shot effects](#shot-visual-effects).

`ReloadRailgunSettings` updates the descriptor immediately after reading
`HitDamage`, using the same `RailgunHitDamage` value as the projectile. Existing
BeginPlay and station-entry calls own this update. Until a turret initializes,
the card shows the authored 350. The ammo reference node must be explicitly
connected to the `WeaponData` setter's Target: an unconnected Target default
does not produce the required receiver in the compiled assignment.

The physical damage class is supplied by the game's
`/Game/Blueprints/DamageTypes/BP_DamageTypePhysicalForce`. Its editor reference
is an empty UE 5.8 `BlueprintFactory` stub with native `VoyageDamageType` parent,
checked against Steam build 27464364. `BlueprintText.Role=stub` excludes it from
the release. Recheck its identity and parent after a game update.

Use the shared [unversioned header and tagged properties](../../docs/voyage-cooked-asset-toolchain-knowledge.md#unversioned-headers-with-tagged-properties).
The loaded item's `DropVariations[0].RenderAsset` must retain
`SM_Cassette_Case`. With native versions stored, that reference can become
null even when the cooked export contains the correct path.
If its serialization changes, drop a newly fabricated item and verify both
the frame and gravity. Comparing decoded properties alone missed this failure.

`CraftAmount=1` and `MaxDropCount=1` make each fabricated pickup represent one
round. The primary icon is mod-owned. The drop RenderAsset and
`Fabricator/AmmoCassette/BP_RailgunAmmoCassette` reference the shared model: the
inherited native `MeshComponent` renders the saved cassette carrier mesh, while direct
SCS children reuse the other visible meshes, materials and relative transforms
from the first cassette subtree. All six gun cassette slots reuse those imported
assets. The native carrier owns one simple collision box enclosing the selected
render meshes in carrier space.

The ammo is an inventory/fabrication item; the operator and projectile Blueprint
own firing and damage. It needs no complete stock Sniper Rod weapon graph and
does not override a stock Rod package. Its reduced fields are not a contract for
firing this item through a stock sniper rifle. Preserve native carrier and owned
identities, usable geometry/collision and nonempty render subtrees; topology,
decorative names and material/texture counts may change.

Game consumer behavior belongs to [item fabrication and
pickup](../../docs/voyage-item-fabrication-and-pickup-knowledge.md).
The editor mirror and catalogue contract belong to [DataAsset
serialization](#primary-asset-serialization).

## Magazine inventory

The persistent gun module owns `RailgunAmmoInventory`, a native
`VoyageInventoryWeightLimitedComponent`. Its actor validator accepts only a
valid reference to the owned ammo item; the validator's inventory argument may
be the player's source inventory and is not compared to the module inventory.
The mass budget must remain six times the maintained ammo item's weight. An
ammo-weight change requires a matching update to the module's inventory
template; check their agreement when accepting either change. The existing
`ReceiveBeginPlay` chain calls native
`SetMaxWeightLimit` to initialize effective capacity; serialized defaults alone
were insufficient.

The magazine has one on-foot interaction target. At the `AmmoMagazine_6Slot`
anchor, `RailgunAmmoInventoryQuery` feeds the shell's
`RailgunAmmoInventoryInteraction` (part 100). `GetInteractiveProvidedActions`
handles that component only. The electrical socket keeps its own interaction.

| Character action | Behavior at the magazine |
| --- | --- |
| `IAV_Interact` | Open the stock container overlay through the triggering controller's `OnPlayerInteraction`. The shell's `InteractGetInventory` returns `ModuleComponent.GetInternalInventory()` for part 100. |
| `IAV_InteractTwo` | Enter when the station accepts the character. |
| `IAV_InteractThree` | Hold for 0.25 seconds to call `QuickReloadFromAction` once and fill the magazine from the triggering character's `WeightInventory`. |

The shell offers the quick-reload card when the character's inventory reports
`HasItem(AcceptedRailgunAmmo)`. The card is enabled when the magazine's
`GetRemainingWeightSpace()` is at least the weight of one round. With spare rounds
on the player and a full magazine, it stays visible and disabled with the stock
localized `ST_Inventory.ContainerIsFull` reason. After the fill, the shell calls
`FlushHoverComponent` once on the triggering pawn's pointer detector. The HUD
can then disable or hide the card while the player keeps aiming at the magazine.

Seated reload uses the character captured as `OriginalPlayerPawn` on station
entry. After possession is confirmed, the operator casts that pawn to the exact
`VoyageBaseCharacter` owner and caches its `WeightInventory`; it never uses the
newly possessed player pawn or performs world discovery. The gun-side target is
the concrete module's native `GetInternalInventory()` result, and the accepted
item is the shell's exact `AcceptedRailgunAmmo` reference. Both inventory
references are bound to their native `OnInventoryChanged` delegate;
unpossession, EndPlay, and re-entry remove old bindings before clearing or
replacing the cached references.

During local station control, the seated reload hint is enabled when the
character carries the accepted item and the magazine has room for one round.
The seated action provider reads the cached result for `bEnabled`.
The mapped Reload action fires on Enhanced Input `Started`, refreshes that
result and passes the cached character inventory to the shell when eligible.

Both actions call `FillMagazineFromInventory` on the shell. After validating the
source, target and ammunition, the function transfers one batch.

1. Compute `floor(GetRemainingWeightSpace() / AcceptedRailgunAmmo.Weight)` with
   `SafeDivide`. Return if fewer than one whole round fits. Free weight covers
   the entire magazine, including rounds spread across several stacks.
2. Call `source.RemoveItem(AcceptedRailgunAmmo, roundsThatFit, -1, true)` once.
   Slot `-1` lets the inventory draw from any matching stacks. Return if the
   number actually removed is zero or negative.
3. Set `FVoyageItemData.ItemCount` to the number removed and call `target.AddItem`
   once with stacking and change notifications enabled. For example, with room
   for five rounds and carried stacks of one and two, the gun receives three.

The source debit is final. If the target rejects all or part of the batch,
the action ends and the unaccepted rounds are lost.

The shell's saved graphs bind the six ordered cassette roots listed under
[model bindings](#model-bindings); each must have a nonempty render subtree. Their render
descendants are hidden by default; internal mesh composition may change while
those roles remain valid. Each gun instance binds a parameterless callback to
its owned inventory's native `OnInventoryChanged` multicast delegate. The
callback sums `ItemCount` only for the exact Railgun ammunition asset, clamps
presentation to six, and updates the six cassette subtrees only when that count
changes. `ReceiveBeginPlay` performs an initial forced synchronization after
binding. The exact inherited persistent post-load event performs another forced
synchronization on the next tick, without duplicating the binding. This
presentation path does not mutate inventory state, hide neighboring ammo-bin
geometry, or depend on an operator entering the gun.

See the shared [filtered inventory contract](../../docs/voyage-item-fabrication-and-pickup-knowledge.md#filtered-module-inventories-refinery-reference)
for the stock module inventory and validator behavior.

### Fire transaction

The fire path treats the owned native inventory as authority; neither the
six-slot model state nor the HUD count cache can authorize a shot. It resolves
the exact accepted Railgun ammunition, captures a live occupied slot, verifies
that slot's exact item and positive count, and creates a deferred inactive shot
before spending resources. The input request is claimed before native calls that
may dispatch delegates. Native exact energy removal runs first, followed without
a latent gap by native `RemoveItem` for one round with notifications enabled.
Its return value is not a control-flow gate: after the validated live precheck
and exact energy debit, the graph finishes the projectile and effects without
refund, retry, queue or persistent fault state. Empty inventory or insufficient
charge fails the precheck and produces no projectile, sound, damage, ammo debit
or energy debit; automatic charging remains independent of magazine state. The
shot removes the configured required energy amount; it does not unconditionally
zero a store that also includes service capacity.

## Shot visual effects

`BP_RailgunTestShot` initializes collision at runtime as `WorldDynamic` with
every channel blocked; omitted editor defaults cannot be assumed to match native
runtime construction. On a blocking hit, the projectile registers an
`AreaEffect` attack with inner and outer radii of 10 cm and the configured
damage. Its flight collision sphere remains 1 cm; the impact radius does not
widen the flight collision. Travel speed is capped at 200000 cm/s and reduced
to the remaining target distance divided by delta time near the target. It is
a moving projectile, not a hitscan weapon. Visual effects do not own projectile
motion or hit authority.

The stock `/Game/VFX/Environment/Interactive/NS_Explosion_SeaMine` system can be
split per spawned Niagara component without copying or modifying the stock
asset. Calling `UFXSystemComponent.SetEmitterEnable` before activation uses two
explicit masks from the current 14-emitter stock system. Fountain mode enables
`Drop_Tower`, `Tower`, `Spikes` and `Core_Drops`; impact mode enables
`FireExplode`, `spark`, `spark_l`, `shockwave`, `Spark001`, `Core_Smoke001`,
`SmallerPieces` and `BigPieces`. `BigPieceSplash` and `SmallPieceSplash` remain
disabled in both modes. A water miss uses only the fountain effect; a damaging
Talon-shark impact uses fire and smoke.

Production effects use a mod-owned transient Blueprint helper with an owned
inactive Niagara component. Each instance applies one of these masks, activates
independently and has a ten-second maximum actor lifetime. This keeps an effect
alive after its projectile stops while preventing one hit from destroying or
reconfiguring another hit's effect. The helper stores only a runtime reference
to the stock system; no stock VFX package is copied, patched or registered by
Railgun.

The editor-only native mirror for water lookup is
`/Script/Voyage.VoyageMiscBlueprintFunctionLibrary`. The consumed signatures are
`GetActorWorld(AActor*) -> UWorld*` and `GetWaterHeightAtLocation(UWorld*,
FVector) -> float`. Earlier native behavior inspection found the `-100000 cm`
sentinel and water-body bounds/query filtering; the signatures alone do not
establish that the current implementation has identical internals. A valid
gameplay world, bounded segment sampling and a verified near-surface residual
are therefore required; a single endpoint value, zero height, or the function
alone is not a universal exact-surface contract. This API and its limits are
fingerprint-bound.

The projectile applies the explosion on a real blocking hit and checks only
finite travelled projectile segments for the first accepted water-surface
crossing. Exhaustive collision ordering, submerged-target, save/load,
multiplayer and performance guarantees are outside the established coverage.

The above-water wake path uses the fingerprint-bound
`VoyageWeatherSubsystem.AddFluidImpulse(FVoyageFluidImpulse)` contract directly;
the subsystem derives from `TickableWorldSubsystem`, and the impulse contains
location, two-dimensional direction, radius and strength. One transient
controller per shot samples only already travelled segments over the first 500
metres, with two-metre spacing and cross-frame remainder carry. Its bounded
arrays hold at most 256 valid queried surface positions. Water lookup is made
eight metres below each trajectory point to satisfy the confirmed native
height-query bounds gate; only finite surfaces zero to eight metres below the
original trajectory are accepted.

Each accepted point submits a radius-two-metre impulse on every controller tick
for at most 0.25 seconds. Strength is held constant over that interval and is
bounded by `0.2`, with linear height falloff to zero at eight metres; it is not
scaled by delta time, velocity or projectile mass. The controller stops
accepting at the preview limit or when the shot finishes, destroys itself after
the last short tail, and has a one-second hard lifetime. It is independent of
the first-crossing fountain and direct-hit attack paths. It is not an exact
reconstruction of the stock attack consumer. Exhaustive height/distance,
obstacle-clipping, frame-rate and performance guarantees are outside the
established coverage.

`AddFluidImpulse` enqueues an impulse; it does not acknowledge visible output.
Stock FluidNinja queue consumption and simulation-area placement are not owned
by this mod. Queue-consumer behavior remains unestablished; the configured query
bounds do not guarantee a visible wake at every world position.

## Compatibility limits

The established runtime scope is single-player, including magazine save/reload.
Controller hardware, exhaustive remapping, multiplayer, cable/operator-entry
edge cases, all target-specific damage/effect combinations and forced native
inventory rejection are outside that scope. Native mirrors are partial editor
contracts, not a complete game API or shipping ABI.

The fire transaction does not branch on an unexpected native inventory-removal
rejection after its live precheck and energy debit; that failure case remains
outside the established runtime coverage and does not lock later shots.
Water/effect-specific limits are stated with their owners above.

For game updates, follow the [shared candidate workflow](../../docs/release-and-installation-rule.md#game-update-and-candidate-builds).
An earlier native observation or a successful editor check does not establish
new runtime compatibility.
