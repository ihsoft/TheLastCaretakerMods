# Voyage save inspection

Run `tools/voyage_save.py` from the repository root with 64-bit Python 3.8+
on Windows. Every command reads a compressed world slot directly, leaves it
intact and returns JSON on stdout. For command help use `find --help`,
`actor --help` or `unpack --help`.

## Select inputs

List local Steam world slots, then set `$before` and optionally `$after` to
the full paths you intend to examine. Use slots from the same playthrough
in chronological order. Save numbers can be reused. Account, settings and
mod-specific saves have other layouts.

```powershell
Get-ChildItem "$env:USERPROFILE/AppData/Local/Voyage/Saved/SaveGames/*/*.sav" -File |
    Where-Object BaseName -Match '^\d+_(AutoSave_)?\d+$' |
    Sort-Object LastWriteTime -Descending |
    Select-Object FullName, LastWriteTime
```

The examples use `python`. If it resolves to the Windows Store alias in Codex,
use `& "$env:USERPROFILE/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe"`
in its place. The tool loads Oodle from UnrealBuildTool in
`P:/UnrealEngine/UE_5.8`. To select another installation, put
`--engine-root "D:/Epic Games/UE_5.8"` before the subcommand.

## Find actors

```powershell
python -B tools/voyage_save.py find $before --item Robot_22 --cell 80:5
python -B tools/voyage_save.py find $before --class SkeletalMeshActor --limit 5
```

Supply at least one filter. `--item` matches a substring of the saved asset
name and `--class` matches a substring of the class path, both case-insensitive.
`--cell` matches the full cell key (use `--cell=-2:5` for a leading minus).
All supplied filters must match. Item search covers the actor's own
soft-item-to-count map. Component inventories require separate inspection.

`total` counts all matching actor records. `matches` returns the first 20 by
default. Narrow the filters or raise `--limit` to see more. Choose a record
by world, cell, actor name and assets, then pass its `id` string to `actor`.
Keep hexadecimal IDs as strings to preserve all 64 bits.

## Inspect an actor

```powershell
python -B tools/voyage_save.py actor $before 0x8000000258f7558a
python -B tools/voyage_save.py actor $before 0x8000000258f7558a --compare $after
```

Pass a decimal or `0x`-prefixed unsigned 64-bit persistent ID. The examples
illustrate the syntax. Substitute an ID from your save.

The `worlds` object describes the first save. `records` gives matching
entries in `PersistentActors`, including cell, class, actor name and the actor's
serialized item map when available. `links` gives the saved keys and values involving the ID
in `ReplacedActorReferences`, `ReplacedActorRuntimeIdMap` and
`UnloadedReplacementActors`. A link can survive the actor record.

`--compare` adds `changes` grouped by world with `before` and `after` for each
changed field. For example, `records.after: []` with no change to `links`
means the record disappeared and the reported links agree. The cause requires
separate evidence. An empty `changes` object means all reported fields agree.

## Unpack

```powershell
python -B tools/voyage_save.py unpack $before Tmp/voyage-save/before.gvas
```

Use this for raw analysis beyond the actor queries. The result gives the
absolute `output` path and `bytes` written. The file starts with `GVAS`.
Choose a fresh output path under `Tmp/voyage-save/` for each export.

## Interpret failures

Exit 0 includes an empty search or lookup. Check the slot and filters first.
An actor may have only a replacement link, so use `actor` with a known ID
even when `find` has no matching record.

Exit 2 indicates a usage error. Exit 1 reports a read, format, dependency or
output error on stderr. Check the named path, choose a new destination for
an existing output, or point `--engine-root` at the UE installation containing
`Engine/Binaries/DotNET/UnrealBuildTool/runtimes/win-x64/native/oo2core.dll`.
For a format failure, check for a complete world slot. The supported input is
UE archive v2 with single Oodle blocks up to 128 KiB. Actor queries require
the Voyage GVAS v3 layout. Preserve the diagnostic if a valid slot fails.
