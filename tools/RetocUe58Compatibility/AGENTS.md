# retoc UE 5.8 compatibility index

This component owns the narrow retoc compatibility build required by Voyage UE
5.8 legacy packages. Normal asset and release tools resolve the canonical binary
themselves; do not build this component as a routine preflight.

- [Toolchain maintenance](../toolchain-maintenance.md): publish or repair the
  canonical retoc binary or build a private candidate.
- [Cooked-asset knowledge](../../docs/voyage-cooked-asset-toolchain-knowledge.md):
  the legacy import-layout boundary that requires this compatibility path.

For a private build from a clean local fork, run
`python -m tools.voyage_tools.prepare retoc --sources .tools --output Tmp/VoyageTools/<new-name>`.
Use the resulting CLI with the [compatibility controls](../toolchain-validation.md#retoc-import-compatibility)
when changing the reader or writer.
