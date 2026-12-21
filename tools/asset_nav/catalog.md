# AssetNav catalog operations

[AssetNav query index](AGENTS.md)

## Shared query server

Run CLI queries as usual. The first query starts a background process for
this checkout using the caller's Python environment. Later clients share it.
Each query opens its own SQLite readers. AssetNav still checks the installed
inputs on every request. Independent reads can proceed during a snapshot update.

```powershell
python -m tools.asset_nav projects
python -m tools.asset_nav server status
python -m tools.asset_nav --direct projects
python -m tools.asset_nav server stop
```

- `server status` shows the process ID, idle timeout and `active` count.
  This includes accepted queries waiting for a worker or a shared index.
  Both controls remain available when all query workers are busy.
- Neither control command starts a server or resets its timer. The server
  exits after 15 minutes without queries. `server stop` lets accepted work
  finish, including queued queries. Wait for `offline` before replacing
  reader assemblies that a worker may have loaded.
- `--direct` goes **before** the query name. The CLI also runs locally with a
  warning if it cannot connect before dispatch, for example when a sandbox
  blocks named pipes. If the connection is lost after dispatch, check the
  reported failure before retrying. The CLI never replays an uncertain request.
- `build`, `index-project`, `index-mod` and `index-pak` always run in the invoking process.
  They use the same writer locks as automatic refresh.

## Automatic refresh

Run a query against the installed game directly. AssetNav creates a missing
catalog, resumes matching work or replaces a stale catalog before answering.
Allow several minutes and room for a second database on the first request
after an update. Other queries needing the same work wait for the writer
and recheck the inputs. A failed refresh never authorizes a stale answer.

- Stock queries leave mod and project snapshots alone. `--project ID` reads
  the [saved project](examples/projects.md#index-a-project) on demand.
  `projects` and `project-users` cover eligible local projects.
- Register [cooked containers](examples/mods.md#index-a-build) with `index-mod`
  once per ID and Steam build. Mod queries refresh registered paths only.
  For a moved build, register the new paths under the same ID.
- Check `missing`, `stale` and `excludedStale` in group results. A failed
  snapshot contributes no relationships. A query depending on that
  specific snapshot fails. Continue with [focused inspection](../voyage_tools/docs/asset-inspection.md)
  if inputs are unavailable or results are inconclusive.
- [Update comparisons](examples/updates.md#compare-steam-builds) with an
  implicit target refresh the installed side only. Two explicit build IDs
  select retained data. A layout-only `schema-diff` uses no catalog.
  Named `--run` package catalogs require manual maintenance.
- [PAK file queries](examples/mods.md#pak-files) use a separate `paks.sqlite`
  alongside the package catalog. The first lookup indexes the selected
  archives. Later queries check paths, sizes, modification times and reader
  revision, refreshing changed archives under a separate writer lock.
  Changes preserving all file metadata can go undetected. Explicit
  `index-pak` registration forces a read of the listed mod archives.
  Use `--run` for an isolated index and registrations. PAK paths are
  always live, including in named runs. No package scan or USMAP is required.
- [Content searches](examples/mods.md#search-pak-content) reuse the same
  database. File, format and culture filters narrow the first indexing pass.
  A changed archive invalidates its cached documents even if a path query
  detects the change first. Unreadable documents are reported in `gaps`
  and retried on the next matching search. Other package queries remain
  independent of this work.
- [Registration queries](examples/mods.md#asset-registrations) cache decoded
  `AssetRegistry.bin` records with the PAK inventory. Provider links are
  resolved at query time against existing package catalogs. Refresh of the
  installed package snapshots runs outside the PAK writer lock. An isolated
  PAK run can read registrations without a package graph.
- A finished `partial` pass is usable with known gaps. Only explicit
  `build --retry` schedules retries for those packages.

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
  batches of 50. Resume with `build` to finish pending work. Named `--run`
  graph queries see committed batches. Blueprint logic and reflection require the completed pass.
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

AssetNav records the mapping path, size and modification time before scanning
and checks them again before publication. A mapping or reader change requires
fresh package decoding. A change limited to the shipping executable refreshes
native evidence without decoding completed packages again. A changed Steam
build gets its own directory. For a manual replacement use the following command.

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

- The catalog uses [strict inspection](../voyage_tools/docs/asset-inspection.md#strict-python-inspection).
  Each `packages` row stores a container path and the virtual name from the
  package header when available. Compare `exports` with `readable`. Join
  `issues` by `path`. A null `ordinal` means a package-level issue.
- For ACL animation errors involving `CUE4Parse-Natives`, use the
  [ACL build](../voyage_tools/docs/toolchain-maintenance.md#cue4parse-and-acl) and rebuild the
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
the [inspection group](../voyage_tools/docs/toolchain-maintenance.md#python-dependencies). See
`reflection.behavior` in the report and `nativeCoverage` in query results.
Compare `directHelperCalls` with `delegateSites` to identify calls with
unresolved arguments. Subtract `inlineRemovals` from the removal count for
that comparison. `namedEvents` and `candidateEvents` count separate sets
of sites. `sourceKinds` counts operations by [source evidence](examples/native.md#trace-the-event-source).
A known source type can still leave the event unresolved.
`weakReferences` counts operations using weak lookups, including `weakFieldOffsets`
with a traced receiver field. `counterpartPairs` counts pairs once.
`counterpartEventHints` counts sites without a resolved event whose
counterpart has one. These diagnostics overlap the site counts.

For [native field accesses](examples/native.md#native-field-accesses),
`fieldLayouts` counts mapped fields with supported storage. `fieldScans`
separates dispatch wrappers from candidate implementation targets.
`fieldAccesses` counts matched instructions. Each read-modify-write appears
once under `read-write`, even though both query filters include it.

An unavailable decoder leaves
the rest of the catalog usable and reports the reason. Restore the
dependencies and rerun `build`, or continue with focused inspection.
