# Asset references and stored values

[AssetNav query index](../AGENTS.md)

## Stock asset graph

Queries read SQLite for the installed Steam build. Use [focused inspection](../../voyage_tools/docs/asset-inspection.md#find-an-asset-or-query-mappings)
and relevant code for missing or inconclusive evidence.

```powershell
python -m tools.asset_nav find Mooring
python -m tools.asset_nav refs BP_ModuleCable_Mooring
python -m tools.asset_nav users DA_Cable_Mooring --depth 2 --limit 10
python -m tools.asset_nav path BP_ModuleCable_Mooring SM_CableReel_Electric
python -m tools.asset_nav evidence BP_ModuleCable_Mooring SM_Mooring_CableSocket_Out
python -m tools.asset_nav unresolved DA_Cable_Mooring
python -m tools.asset_nav view DA_Cable_Mooring
```

- `find` matches a literal fragment. For other queries give an exact virtual
  package name such as `/Game/Data/Assets/Cable/DA_Cable_Mooring` or a unique
  leaf name. Use the full name when a leaf exists under multiple mounts.
- `refs` follows outgoing links. `users` walks incoming links. The arrows
  always point from the referencing package to its target. Each reached
  package appears once with a shortest hop from the preceding level.
  `path` returns one shortest directed chain from source to destination.
  `--depth` defaults to one hop for lists and six for paths.
- Restrict every hop with `--kind object` (paired ObjectName and ObjectPath),
  `soft` (AssetPathName), `typed` (a type followed by a quoted asset path)
  or `table` (TableId). These identify serialized forms. They do not
  establish whether the game loads a dependency at runtime.
- `evidence` lists occurrences for one directed pair. `ordinal` is the
  original zero-based source export index and `field` is a JSON Pointer
  inside it. `reference` preserves the target path and its object suffix.
  `unresolved` lists occurrences without a matching catalog package.
  List queries return up to 20 rows by default. Use `--limit` to see more.
- The graph excludes same-package references, native script packages and
  arbitrary text. Dynamic references, unsupported representations and
  unreadable exports can leave gaps. Check `coverage`, the parser revision
  and package statuses before drawing conclusions. A negative result applies
  only to the indexed forms and depth. Follow up with focused inspection.
- `view` writes a standalone HTML snapshot under `Tmp/tools/AssetNav/views/`
  once no packages are pending. Each call returns a new file, even for the
  same starting package. Open that file in a modern browser
  with gzip DecompressionStream support. Click a name to navigate, or a count
  to inspect the fields. Regenerate the snapshot after rebuilding the graph.

## Stock asset properties

Use the [stock catalog](../catalog.md#stock-package-catalog) to compare a serialized
instance with its templates or find all readable exports using a value.
If the index is unavailable, incomplete or inconclusive, continue with
[strict inspection](../../voyage_tools/docs/asset-inspection.md#strict-python-inspection) and relevant code.

```powershell
python -m tools.asset_nav objects BP_PlayingWidget --type BP_VoyageTaskListWidget_C
python -m tools.asset_nav props BP_PlayingWidget --object TaskListWidget
python -m tools.asset_nav get BP_ModuleCable_Mooring BlockedErrorText --cdo
python -m tools.asset_nav get DA_Cable_Mooring /Properties/DropVariations/0/RenderAsset/AssetPathName --export 0
python -m tools.asset_nav search bShowAllTasks --value false --type BP_VoyageTaskListWidget_C
```

- `objects` lists readable exports. Select one for `props` or `get` by
  zero-based `--export`, exact `--object` name or `--cdo` (class default
  object). An ambiguous selection shows up to five candidate export numbers,
  names and types. For identically named widget slots, compare the local
  `Content` references. A saved project can contain both the editor widget
  tree and the generated class tree. Pass the chosen number as `--export N`
  or MCP `export`. Recheck the number in each package or build.
- `props` lists visible top-level fields. `get` returns declarations nearest
  first. Each `depth` indexes the `chain` of objects starting with the
  selected export. Check `found` and `stoppedAt` before interpreting absence.
- `search` matches a property name across packages. Each result identifies
  its declaring package and export in `source` and `sourceOrdinal`.
  Filter by export `--type` or exact serialized `--value` (JSON or a plain
  string). JSON numbers compare by value, so `1000000`, `1000000.0` and
  `1e6` match each other. Strings and booleans remain distinct from numbers,
  including inside objects and arrays. The filter applies after resolving
  overrides. Use `--local` for all explicit declarations or `--overrides`
  for those shadowing another declaration, even if their values are equal.
- For lists, `--limit` defaults to 20. Use `--full` only when a value preview
  is insufficient. Property queries read SQLite without launching Unreal.

The nearest declaration in the export's `Properties` wins, including
`false`, zero, null and empty containers. `local` means a declaration on the
selected object with no known serialized ancestor value. `override` means an
explicit declaration shadows an ancestor. `inherited` points to an ancestor.
Resolve a nested JSON Pointer **within the winning top-level value**.
A missing member stays unknown. AssetNav does not merge struct fragments,
append arrays or rebind object references to a live instance.

The reader follows an explicit `Template` first. Only when it is absent
can an exact generated class supply its CDO or a CDO follow its superclass
to the parent CDO. Unreadable targets and cycles stop traversal. Native
defaults, construction scripts and live changes can affect runtime values.
