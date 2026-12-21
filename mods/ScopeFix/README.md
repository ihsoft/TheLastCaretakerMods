# ScopeFix

Adjusts electric-rifle and RedDot aiming-camera offsets for more consistent long-range alignment.

Follow the [Python build setup](../../tools/voyage_tools/docs/release-build.md#python-builds)
and set `game_root` and `engine_root`. Run `python -m tools.voyage_tools.prepare retoc`
for extraction of the two stock packages. Packaging uses UnrealPak and the UE 5.8
serialization libraries. This stock patch needs no Unreal project or editor session.
Run from the repository root.

```text
python -B -m mods.ScopeFix.build_scope_fix
```
