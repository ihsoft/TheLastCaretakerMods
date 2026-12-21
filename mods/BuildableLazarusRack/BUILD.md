# Build and verify the compact Lazarus Rack

## Sources

Edit the actor and screen under `Project/Content/Mods/BuildableLazarusRack`
through the [Blueprint workspace](../../tools/BlueprintText/docs/blueprint-workspace.md) on a
disposable project copy. Keep the mesh, water material and icon in that
same content directory. See [asset provenance](source-provenance.md) for
stock paths and editor declarations. The native Voyage module belongs to
the game. Editor stand-ins must stay out of the installed container.

Use [chamber_mod()](build_lazarus_rack.py) and its
[copy_project](../../tools/voyage_tools/docs/release-build.md#voyage-primary-assets) method
to prepare the working copy with the shared Voyage primary asset declarations.
Open the [skill and item](ARCHITECTURE.md#research-and-construction) in a
separate [DataAsset workspace](../../tools/BlueprintText/docs/blueprint-workspace.md#edit-an-existing-dataasset).
The item's owned `BP_CraftingLocationGenerator_Default_C_0` holds `MaxRange`
in centimeters. Review the saved properties and accept only the intended
files before building. Review [game dependencies](source-provenance.md#skill-and-item)
after updates. Keep the chamber's definitions independent of the facility's.

## Compact chamber mesh

The [producer](build_lazarus_rack.py) declares a [mesh recipe](chamber_mesh.py)
for `SM_CompactLazarusRack`. Voyage Tools regenerates the mesh when it is
missing or its source Steam build changes. Review the [stock inputs and
seat cut](source-provenance.md#compact-chamber-mesh) if a refresh fails.

For local tests, edit the saved mesh and preserve its metadata. To make
the change survive regeneration, update `make_chamber` or remove the
`derive_static_mesh` declaration and maintain the mesh in the editor.
Keep `require_static_mesh` for the packed geometry check. See the
[refresh rules](../../tools/voyage_tools/docs/release-build.md#derived-staticmeshes) for
testing recipe changes and handling an unmarked mesh.

## Build and install

Complete the [Voyage Tools setup](../../tools/voyage_tools/docs/release-build.md#prepare-a-checkout)
with both game and engine paths. Run from the repository root.

```text
python -B -m mods.BuildableLazarusRack.build_lazarus_rack
```

Voyage Tools discovers and cooks the saved project packages, skips
`BlueprintText.Role=stub` assets and checks the packed inventory. Expect
the five chamber packages plus the skill and item. Before producing the ZIP,
Voyage Tools [checks the packed mesh](../../tools/voyage_tools/docs/release-build.md#packed-staticmesh-checks).
The chamber requires a successful Nanite decode with at least one triangle.

Close Voyage and pass the returned `releaseManifestPath` to the
[Python installer](../../tools/voyage_tools/docs/release-installation.md#python-candidates).
For a local candidate built with uncommitted changes use

```text
python -B -m tools.voyage_tools.install --release-manifest '<releaseManifestPath>' --allow-dirty-source
```

Use `--validate-only` to check the candidate without changing the game.
The installer deploys `BuildableLazarusRack.pak`, `.utoc` and `.ucas` under
`Voyage/Content/Paks/` and the plugin descriptor under
`Voyage/Mods/BuildableLazarusRackCatalogue/`. The PAK contains the catalogue
registry. When upgrading from the experimental patch, move all three
`BuildableLazarusRack_P` files out of the game with Voyage closed.
The installer targets different filenames and would leave that patch active.

## In-game check

Use a separate save. Check [older chambers](ARCHITECTURE.md#research-and-construction)
on a copy of a patch-era save. Check the [operating states](ARCHITECTURE.md#power-and-water)
on the installed candidate. Compare flow on a newly built, fully intact
chamber. A saved chamber built with an older recipe can have low structural
integrity and reduced water throughput even with a nominal pod display.

1. Research the tier 21 skill. Compare the icon and description with the
   fabricator. Check the parts, floor contact, ten-second build, maintenance
   prompt and five-second dismantle on a newly placed chamber.
2. With electricity alone, check the 2.5 kW demand, light and steam. Try
   an empty pod, then a live seed with time already elapsed. Only the
   seeded pod should latch. Watch the lift, minimum mist, critical display
   and continuing countdown. An empty chamber should use no water.
3. Supply 100 L/h of fresh water. Check the rise, rings, visible seed,
   nominal display and suspended clock. Interrupt water upstream, then
   by disconnecting the hose. Both should leave the lamp on. Restore water
   midway through a drain and check for smooth reversal without redocking.
4. Interrupt power. Check the light and mist go out once native power
   runs out. The pod stays attached. Restore power and check recovery.
5. Load inside the 3 m trigger of an empty chamber. Leave the area, switch
   power off and on from outside, then return and drop a live pod. Check
   the lamp responds while away and capture resumes on return.
6. Reload with a cooled pod attached and the player away. Check the pod
   returns to the upper mount without replaying the lift. Take it and
   check for a fresh two-hour timer, the original screen and no lingering
   mist. Redock immediately. Repeat pickup during the lift and during a
   dry countdown. The latter must preserve the remaining time. Watch for
   late flashes on both the released pod and a pod moved to another rack.
7. Dismantle an occupied chamber and check that the pod is released.
   Check an ordinary facility rack still has its growth interface.
