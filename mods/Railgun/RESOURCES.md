# Railgun resources

## Model

The saved meshes, materials and hierarchy in [the project](Project/Voyage.uproject)
own the model. `Assets/Model/Railgun.glb` is a review and editing copy.
Preview the saved assembly through [BPT](../../tools/BlueprintText/docs/blueprint-workspace.md#preview-a-project-model)
with `/Game/Mods/Railgun/Module/BP_Module_Railgun`. Use the [GLB viewer](../../tools/glb/docs/glb-tools.md)
for the external copy.

For an explicitly requested replacement, [import the complete GLB](../../tools/project_assets/docs/unreal-glb-import.md)
into a fresh content directory in a working copy. Inspect `BP_Model` and
integrate its hierarchy with the existing gameplay shell. Preserve the
[model bindings](ARCHITECTURE.md#model-bindings). Check yaw and pitch around
their authored pivots. The muzzle and its descendants must follow while
the base and unrelated branches stay fixed. Check cassette visibility,
indicators, sockets, interaction areas and placement and pickup collision
in the working project, then verify the affected behavior in game.

The materials use embedded Windows D3D shaders. Check appearance in game
after changing the materials or [shader packaging](../../docs/voyage-cooked-asset-toolchain-knowledge.md#self-contained-materials-in-additive-mods).

## Images and audio

Use the [resource tool](../../tools/project_assets/docs/unreal-resources.md)
for export or replacement in a working project.

| Resource | Asset below `/Game/Mods/Railgun/` |
| --- | --- |
| Scope mask | `Station/T_RailgunOpticalMask` |
| Ready, charging and offline icons | `Station/T_RailgunStatusReady`, `Station/T_RailgunStatusCharging`, `Station/T_RailgunStatusOffline` |
| HUD ammunition indicator | `Station/T_RailgunAmmoIndicator` |
| Fabricator gun and ammunition icons | `Fabricator/T_RailgunIcon`, `Fabricator/T_RailgunAmmoIcon` |
| Research icon | `Research/T_RailgunSkill` |
| Shot audio | `Station/S_RailgunShotBlast` |

Preserve the image references in the HUD/primary assets and the sound's stock
`SC_SFX` binding unless changing those contracts intentionally. Export current
resources below `Tmp/Railgun/` for visual/audio review.

## Translations

Edit English labels in the assets. The [gather target](Project/Config/Localization/Railgun_Gather.ini)
covers `Content/Mods/Railgun` and `Content/Data/Assets`. Keep symbols such as
the central reticle culture-invariant. For missing or stale translations,
use the [translation workflow](../../tools/voyage_tools/docs/localization.md#fix-translations)
to update the [Russian archive](Project/Content/Localization/Railgun/ru/Railgun.archive).

The charge readout uses Unreal's default Roboto Regular with a fallback for
the multiplication dot in Russian energy units. The HUD uses empty UE 5.8
`FontFactory` assets marked as stubs for `ShareTechMono-Regular_Font` and
`DSEG7Classic-Bold_Font`.
Their package paths and `Font` class match the stock assets checked with AssetNav
on Steam build 27464364. Recheck these identities and the default typefaces
after game updates. For [local HUD previews](../../tools/BlueprintText/docs/blueprint-text.md#local-hud-fonts),
keep font files and generated HTML under `Tmp/`.
