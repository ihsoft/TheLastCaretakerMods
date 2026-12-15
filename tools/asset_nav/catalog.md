# AssetNav catalog operations

[AssetNav query index](AGENTS.md)

Use [index-project](examples/projects.md#index-a-project) for saved editor assets
or [index-mod](examples/mods.md#index-a-build) for independent cooked snapshots.
Stock builds and comparisons leave these snapshots separate.

## Stock package catalog

```powershell
python -m tools.asset_nav build
python -m tools.asset_nav build --retry --limit 100
python -m tools.asset_nav build --run sample --limit 100
python -m tools.asset_nav find Mooring --run sample
```

- `build` (also the default without a command) creates or resumes the catalog
  under `artifacts/asset-nav/steam-<build>/`. Each catalog allows one writer.
  A named `--run` uses a separate directory under `Tmp/tools/AssetNav/`.
  Pass the same name to every command for that catalog.
- `--limit` bounds package attempts for this invocation. Progress commits in
  batches of 50. Resume with `build` to finish pending work. Graph queries
  see committed batches. Blueprint logic and reflection require the completed pass.
  Property queries also require template resolution.
- `--retry` adds previously partial and failed packages after pending work.
  Each is attempted at most once per invocation, fewest attempts first.
  Repeated bounded retries reach later packages even if earlier ones keep
  failing. Retrying the same input may reproduce the same issues.

## Replace a catalog

Queries check the installed Steam build, schema, engine, strict mode,
mapping path, published CUE4Parse revision, ACL mode and stock container
paths before returning data. This checks metadata only. Builds also compare the package
inventory on resume. Plain `build` upgrades matching catalogs to schema 9
in place. It revisits packages with missing function data to store
parameter declarations, compressed bytecode and entry offsets in
`function_data`. From schema 7 it also revisits packages with calls lacking a
`/Script/` reference or an event graph. From schema 6 it also revisits
packages with direct native class parents.
Schema 5 additionally needs packages with subscriptions or unsubscriptions.
Schema 4 also needs packages with Function or supported delegate binding
exports. Schema 3 needs all packages.

The reflection index records the path, size and modification time of the
mapping and shipping executable. If only the executable changed, verify the
installed build and run `build` to refresh registrations. Use `--rebuild`
after replacing a mapping or changing the reader revision, even during a
schema upgrade. A changed Steam build gets its own directory.

```powershell
python -m tools.asset_nav build --rebuild
```

Use `--rebuild` once to start over for the same build, for example after a
reader change. It discards any **staged** pass. Subsequent plain `build`
commands resume that pass. Allow space for both catalogs. Queries keep
using the active catalog if it still matches the source.

The replacement uses `rebuild.sqlite` and `rebuild.json` until all packages
have been attempted. AssetNav checks export and template counts, SQLite
integrity and source identity before replacing `catalog.sqlite`. A finished
`partial` pass can replace the active catalog. If validation or file
replacement fails, the old database stays in place. Resolve the reported
problem and use `build` to retry. Retire obsolete catalogs when no longer
needed.

## Read coverage and diagnostics

The CLI prints JSON to stdout and progress or diagnostics to stderr.
`report.json` summarizes the active catalog and its last productive pass.
Read `invocation` for that pass and the top-level counts for the whole index.

| Exit | Meaning |
| --- | --- |
| 0 | Successful query, including zero matches, or a complete build. |
| 1 | Execution error. Check the diagnostic and use focused inspection as needed. |
| 2 with JSON | Build has pending work (`incomplete`) or finished with known gaps (`partial`). |
| 2 without JSON | Invalid command or arguments. Check the command's `--help`. |

- The catalog uses [strict inspection](../asset-inspection.md#strict-python-inspection).
  Each `packages` row stores a container path and the virtual name from the
  package header when available. Compare `exports` with `readable`. Join
  `issues` by `path`. A null `ordinal` means a package-level issue.
- For ACL animation errors involving `CUE4Parse-Natives`, use the
  [ACL build](../toolchain-maintenance.md#cue4parse-and-acl) and rebuild the
  catalog. For unreadable `VoyageScatterPointTile` objects, check the other
  exports in the map cell separately. The available scatter point mappings
  alone do not establish how the game serialized the points.
- `refs` records individual occurrences. The `edges` view groups matching
  occurrences by directed package pair. `graph.links` counts those pairs,
  while `resolved` and `unresolved` count occurrences.
- `objects` preserves export identity, `properties` stores local JSON fields
  and `bases` records the immediate template or the reason traversal ended.
  Use the reader for complete exports.

## Build native evidence

Plain `build` adds the native index to a matching completed catalog without
revisiting packages. The optional decoder uses `pefile` and `capstone` from
the Python environment or `.tools/energy-inspection-python/`. See
`reflection.behavior` in the report and `nativeCoverage` in query results.
Compare `directHelperCalls` with `delegateSites` to identify calls with
unresolved arguments. Subtract `inlineRemovals` from the removal count for
that comparison. `namedEvents` and `candidateEvents` count separate sets
of sites. `weakReferences` counts lookups, including `weakFieldOffsets`
with a traced receiver field. `counterpartPairs` counts pairs once.
`counterpartEventHints` counts sites without a resolved event whose
counterpart has one. These diagnostics overlap the site counts.
An unavailable decoder leaves
the rest of the catalog usable and reports the reason. Restore the
dependencies and rerun `build`, or continue with focused inspection.
