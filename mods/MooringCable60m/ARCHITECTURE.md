# MooringCable60m architecture

The mooring cable has a 6000 cm deployment limit with a free end and with
both ends connected. The [builder](build_mooring_cable_60m.py) produces a
stock patch from two game packages at their original virtual paths.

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

## Stock overrides

- In `BP_MooringCable_Socket_Male`, the builder selects the
  `VoyageModuleSocketView` component, checks that its integrated cable is
  `DA_Cable_Mooring`, and sets `IntegratedCableLength` to 6000 cm.
- In `BP_ModuleCable_Mooring`, it sets `MaxLengthBase` to 6000 cm on the
  mooring class itself. Other cable classes keep their inherited defaults.

Both edits accept stock limits up to and including 6000 cm. If a game update
raises either limit above 6000 cm, the build stops for review.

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
