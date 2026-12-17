# BoatHUDTotalResources

Displays the Boat's grid-wide Diesel and Electricity totals on its HUD.

[Prepare Voyage Tools](../../tools/release-build.md#prepare-a-checkout).
A missing or outdated [HUD parent](ARCHITECTURE.md) also requires
`python -B -m tools.voyage_tools.prepare uassetapi` for the refresh.
Build from the repository root and use the returned manifest for
[installation](../../tools/release-installation.md#python-candidates).

```sh
python -B -m mods.BoatHUDTotalResources.build_boat_hud_total_resources
```
