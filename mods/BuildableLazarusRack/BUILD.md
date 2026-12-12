# Build and verify the compact Lazarus Rack

## Sources

Edit the actor and screen under `Project/Content/Mods/BuildableLazarusRack`
through the [Blueprint workspace](../../tools/blueprint-workspace.md) on a
disposable project copy. Keep the mesh, water material and icon in that
same content directory. See [asset provenance](source-provenance.md) for
stock paths and editor declarations. The native Voyage module belongs to
the game. Editor stand-ins must stay out of the installed container.

## Build and install

Run the [producer](build_lazarus_rack.py) from the repository root with
Python 3 and Unreal Engine 5.8.

```powershell
python -B mods/BuildableLazarusRack/build_lazarus_rack.py --allow-dirty-source
```

The producer cooks five owned packages, patches the stock engineering
skill and rack item, then checks the final container. It compares both
data assets and checks the actor's item identity, ports, process, effects,
mesh mounts, collision and placement floor. It also decodes the packed
Nanite geometry and checks the ray-tracing proxy and rendering LOD.
Use `--game-root` or `--engine-root` for nonstandard installations.

The output lists the ZIP and manifest under `Tmp/BuildableLazarusRack/`.
Close Voyage and pass that manifest to the [installer](../../tools/release-installation.md).

```powershell
python -B tools/run_powershell.py tools/Install-VoyageRelease.ps1 -ReleaseManifest '<release-manifest.json>' -ExpectedMod BuildableLazarusRack -AllowDirtySource
```

## In-game check

Use a separate save. Check the [operating states](ARCHITECTURE.md#power-and-water)
on the installed candidate.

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
5. Reload with a cooled pod attached. Take it and check for a fresh
   two-hour timer, the original screen and no lingering mist. Redock it.
   Also try pickup during a dry countdown and dismantling while occupied.
   Check an ordinary facility rack still has its growth interface.
