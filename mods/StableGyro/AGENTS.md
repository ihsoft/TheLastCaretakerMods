# StableGyro index

Build from the repository root with `python -B -m mods.StableGyro.build_stable_gyro`.
See the [repository index](../../AGENTS.md) for shared workflows and tools.

- [Architecture](ARCHITECTURE.md): binding implementation contracts, helper
  lifecycle, input, compass, fuel, cargo, saved identities and serialization; read
  the affected sections before changing behavior or dependencies.
- [Project dependencies](ARCHITECTURE.md#project-dependencies) cover item edits
  and the stock class replacement. See [plate geometry](ARCHITECTURE.md#port-and-base-layout)
  for mesh changes.
- [Altitude control](ALTITUDE-CONTROL.md): native hover, vertical-control and fuel
  formulas that bound the mod.
- [Editor-input provenance](ARCHITECTURE.md#editor-input-provenance): reconstructed
  inputs, source-state owners and contract-specific revalidation.
- [Gameplay validation](VALIDATION.md): required scenarios for
  affected behavior; distinguish them from established compatibility.
- [Map UI](ARCHITECTURE.md#minimap-and-interactive-map): player centering,
  coverage, opacity composition and the native interactive overlay.
- [Changelog](CHANGELOG.md): cumulative player-facing notes for publication.
