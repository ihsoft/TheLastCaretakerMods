# Voyage material library index

This project backs `python -m tools.voyage_tools materials` and the
`export_materials` API. Both require an explicit `PbrApproximation` or
`BakeReconstructed` material mode.

- [Material export](../material-export.md) covers outputs, profiles and omissions.
- [Model and material routing](../model-and-material-tools.md): choose between
  model, material, and GLB operations.
- [Toolchain maintenance](../toolchain-maintenance.md): publication and binary
  repair boundaries.

Run the public command before reading source. After deliberate source changes,
run `python -m tools.voyage_tools.prepare material --rebuild` from the repository root.
