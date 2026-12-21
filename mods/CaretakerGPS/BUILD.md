# Building CaretakerGPS

Run the [producer](build_caretaker_gps.py) from the repository root.

```sh
python -B -m mods.CaretakerGPS.build_caretaker_gps
```

Pass the resulting `releaseManifestPath` to the
[shared installer](../../tools/voyage_tools/docs/release-installation.md#python-candidates).
A compatible LogicMods loader creates the actor in game.

## Authoring

For new Voyage members, use [`declare`](../../tools/voyage_tools/docs/release-build.md#editor-declarations-for-blueprint-graphs)
before creating the [LogicMod working copy](../../tools/voyage_tools/docs/release-build.md#project-copies-and-editor-checks)
of [the maintained project](Project/Voyage.uproject). See
[editor declarations](ARCHITECTURE.md#editor-declarations) for game dependencies.

Use the [BlueprintText workspace](../../tools/BlueprintText/docs/blueprint-workspace.md#start-a-workspace)
to export `ModActor` and `Readout` from that copy. Start with the event graph
for timing and visibility, then open the relevant
[reading](ARCHITECTURE.md#readings-and-visibility) or
[guidance](ARCHITECTURE.md#target-selection) graph. Edit the widget tree in
`Readout` for layout changes.

## Validation

The editor and container checks cover compilation, serialization and packaging.
Only `ModActor` and `Readout` should ship under `/Game/Mods/CaretakerGPS/`.

- Dive from the surface and allow up to one second for the first reading.
  Check that readings update every 0.25 seconds and the next check hides
  GPS on resurfacing. Repeat the crossing and enter a dry compartment
  below sea level.
- If a macro has a keyboard shortcut, use it while submerged. Confirm
  that the macro runs and GPS keeps updating.
- Load a save below sea level and check that exactly one readout appears.
  Enter and leave the helm, then dive again. Check that the readout returns
  once and keeps tracking the character.
- Compare coordinates with the map and turn the camera to check heading.
- Check alignment with the bottom of the health panel with and without a
  target. Confirm that the pressure warning stays clear of the text.
- Set a Minimap waypoint, select a loaded locator, then clear the selection.
  The waypoint should return. Check that multiple selections hide guidance.
  Change the waypoint while GPS is hidden and check it on the next dive.
