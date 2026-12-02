# Building Lazarus Return

Run the [candidate build command](README.md) with the configured Unreal editor.
The producer works on a temporary copy of the maintained project. It cooks
`/Game/Mods/LazarusReturn/ModActor`, verifies the single-package container and
writes the DML ZIP and release manifest below `Tmp/LazarusReturn/`. Use the ZIP
and manifest from the same run for [installation](../../tools/release-installation.md).
The archive targets `LogicMods` and requires DML. When migrating from the
bytecode version, take its `LazarusReturn_P` triplet out of the main Paks folder.

Edit ModActor with the [BPT workspace](../../tools/blueprint-workspace.md)
on a disposable copy of the maintained project. Keep the stock-class
declaration in the editor project for the output-inventory property read.

After a game update, complete one growth cycle with Dolly, a consumable memory,
and excess food. Compare the collected items and counts against the expected
remaining inventory. Confirm the pod ejects normally, each remaining item can
be picked up, and the following cycle starts with those slots empty.
For the reverse slot pass, place items in two nonadjacent slots, including
slot zero. If the outlet accepts only part of the upper stack, the remainder
should stay there and the rack should still try the lower slot once.
