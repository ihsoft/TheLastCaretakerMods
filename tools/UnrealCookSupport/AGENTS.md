# Shared cook support index

Private editor-only provider for [Voyage Tools](../voyage_tools/docs/release-build.md#importing-editable-stock-blueprints)
and its [shared cook tests](../docs/mod-setup.md#shared-cook-maintenance-checks).
Mod producers use their build API. Both the manifest commandlet and the
in-process Python entry point use the same inventory and output checks.

- [Toolchain maintenance](../voyage_tools/docs/toolchain-maintenance.md): when changing native code.
- [Editor support](../UnrealEditorSupport/docs/unreal-editor-support.md): provider preparation and reuse.

Keep package selection and serialization policy with the caller. This module
only passes an inventory to the stock cooker and checks the requested output
format. It has no game classes or runtime payload.
