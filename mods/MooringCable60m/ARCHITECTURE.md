# MooringCable60m architecture

The mooring cable has a 6000 cm deployment limit with a free end and with
both ends connected. The [Unreal project](Project/Voyage.uproject) supplies
two Blueprint overrides at their original virtual paths.

## Stock length ownership

`/Game/Blueprints/Cables/BP_ModuleCable_Base` derives from native
`ModulesConnectCable` and sets `MaxLengthBase = 2000` cm. The stock
`BP_ModuleCable_Mooring` child inherits that value. The male mooring socket's
`VoyageModuleSocketViewComponent` selects `DA_Cable_Mooring` as its
`IntegratedCable` and sets `IntegratedCableLength = 2000` cm. The item selects
`BP_ModuleCable_Mooring_C` as its cable class.

Native integrated-cable creation copies the socket's `IntegratedCableLength`
into the cable actor's `MaxLength`. Deployment checks both positive limits,
`MaxLength` and `MaxLengthBase`. `CableSnapLength` is separate from this
deployment limit.

## Project overrides

- In `BP_MooringCable_Socket_Male`, the `VoyageModuleSocketView` component
  template sets `IntegratedCableLength` to 6000 cm.
- In `BP_ModuleCable_Mooring`, the class default object overrides
  `MaxLengthBase` with 6000 cm. Other cable classes keep their inherited defaults.

The [import recipe](build_mooring_cable_60m.py) checks that the socket still
selects `DA_Cable_Mooring` and that neither stock limit exceeds 6000 cm.
These checks run when the project needs stock inputs. An ordinary build
uses the saved values, including edits made through BlueprintText.
Change both fields together and keep permanent adjustments in the recipe
for future imports. Review unrelated transform and physics changes after
a text round trip. Check deployment in game with a free end and with both
ends connected. Towing stretch is a [separate mechanism](#connected-cable-mechanics).

## Editor input provenance

Each imported asset carries its source Steam build in `VoyageTools.SteamBuildId`.
The [importer](../../tools/voyage_tools/docs/release-build.md#importing-editable-stock-blueprints)
reconstructs the data-only Blueprints from stock exports and UE 5.8 reflection.
It restores missing inputs and refreshes assets whose build differs from the
installed game. The Blueprint metadata tracks the required editor dependencies.
The base cable supplies inherited defaults in the editor. Placeholder meshes,
materials, sounds, items and string tables preserve reference identities.
Only the two overrides ship. The game supplies their actual dependencies.

The importer generates the [Voyage declarations](Project/EditorSupport/Source/Voyage/VoyageStubs.h)
in game mapping order and the [constructors](Project/EditorSupport/Source/Voyage/Voyage.cpp)
with stock component names and attachments. The two imports in the recipe
determine which declarations the editor needs. The project owns the module
rules and [collision channels](Project/Config/DefaultEngine.ini). These channels
preserve the socket's collision responses. Recheck these contracts if a game
update changes the reflected types, component hierarchy or channel assignments.

For the child cable, the reconstructed class lacks bit `0x100` of the stock
class flags. UE 5.8 calls this bit `CLASS_Partial`, while CUE4Parse reports
`CLASS_NoExport`. The import comparison allows this difference. Any other
export difference outside the declared edits stops the import.

## Connected cable mechanics

The native payout path adds segments using the actor's `MaxLength` as a ceiling
for eligible endpoint ownership. The exact meaning of its endpoint-owner
predicate has not been established as a reusable contract. Connected cables
can stretch beyond their deployed length under towing load.

The connected force path calculates
`D = CableLengthCurrent - (1 + CableTightness) * NumSegments * CableWidth`.
It applies no force from that path when `D <= 0`. For positive `D`, force
includes
`(D * CableStretchForceMultiplier + CableStretchForceOffset) * CableStrength`,
followed by velocity, mass, clamping and timestep terms. The mod does not
adjust those force parameters.
