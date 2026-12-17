# DonkLiftKeyboardControl rules

These constraints supplement the [repository rules](../../AGENTS.md). The
[architecture](ARCHITECTURE.md) describes current behavior; the shared
[release workflow](../../docs/release-and-installation-rule.md) owns candidate,
archive, installation, and version identities.

## Stock package replacement

- Keep the authored child at the stock forklift path and maintain the relocated
  cooked parent through `PatchMod.inherit(..., preserve_instances=True)`.
  Put the two overrides in the child and all control state in its helper.
- Keep the child free of new reflected fields, including an UberGraphFrame
  or a component variable. Existing map instances depend on the original
  unversioned field order and public object paths.
- Preserve the native subobject names and attachments. When changing the
  vehicle contract, check the child templates, including the lever and light,
  against the imports of real streamed cells.
- Ship the child, parent, forklift input context, private keyboard layout,
  two actions and helper in `DonkLiftKeyboardControl_P`. Exclude editor
  support and marked stubs. Preserve the shared stock keyboard layout.

## Control and HUD boundaries

- Each helper may control only its owning forklift, obtained through the child
  actor's parent. Integrate input only while that forklift is player-controlled;
  never target the globally current player pawn. Clear native input and helper
  state when ownership of player control ends.
- Read bound actions from the forklift and send the integrated values through
  its native setters. Keep neutral at zero and allow both full-scale limits.
  Use the reset action edges so rebinding works without hardcoded key checks.
- Keep the per-frame control path free of object searches, display work,
  logging, and diagnostic state. Supply X/C hints through the native
  provided-action path; do not replace or poll the HUD to impose a visual order.
- Production graphs must not retain probe markers, `PrintString`, `QuitGame`,
  or unused event-observation state. Removing apparently unused Blueprint nodes
  can change cooked bindings; compare against a known-good package and check
  behavior in game after such cleanup.

## Mod-specific game check

Before accepting changed control or HUD behavior, check throttle and steering
in both directions, their limits and native percentages, immediate X/C reset,
localized X/C hints before and after pause, and exit followed by re-entry.
For mapping changes, check rebound resets, analog controls and JetSki input.
For package/schema changes, also stream a POI containing a preplaced forklift
from an existing save; testing only a freshly spawned forklift is insufficient.
