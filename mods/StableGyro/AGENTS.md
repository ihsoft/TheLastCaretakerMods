# StableGyro index

Start with the [repository index](../../AGENTS.md) for shared rules and knowledge.

- [Architecture](ARCHITECTURE.md): binding implementation contracts, helper
  lifecycle, input, compass, fuel, cargo, saved identities and serialization; read
  the affected sections before changing behavior or dependencies.
- [Build and authoring](BUILD.md) covers the source layout, working copies,
  Blueprint editing and candidate builds.
- [Item authoring](BUILD.md#item-authoring) covers BPT edits and the
  replacement to preserve across game updates.
- [Candidate producer](build_stable_gyro.py) declares the item override and
  [plate recipe](mooring_plate.py) for the maintained project.
- [Source updates](BUILD.md#source-updates) covers automatic regeneration,
  local edits and the checks before accepting new assets.
- [Installation](BUILD.md#installation) covers the shared installer and packaged INI.
- [Altitude control](ALTITUDE-CONTROL.md): native hover, vertical-control and fuel
  formulas that bound the mod.
- [Editor-input provenance](ARCHITECTURE.md#editor-input-provenance): reconstructed
  inputs, source-state owners and contract-specific revalidation.
- [Gameplay validation](BUILD.md#gameplay-validation): required scenarios for
  affected behavior; distinguish them from established compatibility.
- [Map UI](ARCHITECTURE.md#minimap-and-interactive-map): player centering,
  coverage, opacity composition and the native interactive overlay.
- [Changelog](CHANGELOG.md): cumulative player-facing notes for publication.
