# DonkLiftKeyboardControl

Adds gradual keyboard throttle and steering control to the DonkLift.

[Prepare Voyage Tools](../../tools/release-build.md#prepare-a-checkout) before building.
Only a [cooked parent refresh](../../tools/release-build.md#inheriting-a-cooked-game-blueprint)
needs the additional `python -B -m tools.voyage_tools.prepare uassetapi` step.
Build from the repository root and use the returned manifest for
[installation](../../tools/release-installation.md#python-candidates).

```sh
python -B -m mods.DonkLiftKeyboardControl.build_donk_lift_keyboard_control
```
