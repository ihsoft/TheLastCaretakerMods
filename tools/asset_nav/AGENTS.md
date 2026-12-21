# AssetNav query index

For mod work use the public `assetnav` MCP tools or CLI. Choose a query by
question below. Use its MCP schema or CLI `--help` for arguments. Leave
AssetNav source files and internal databases to tool maintainers.
If a query is missing from this chat, run it through the CLI even if other
AssetNav tools are visible. MCP uses underscores in place of hyphens and named arguments.
For example, call `users` with `{"asset":"BP_VoyageTaskListWidget","depth":2}`
or `projects` with `{"project":"CaretakerGPS"}`. Check the returned coverage.
Use [connection diagnostics](maintenance.md#codex-mcp) if needed.

For CLI access and manual maintenance, use the
[Voyage Tools Python environment](../voyage_tools/docs/release-build.md#python-builds) from the
repository root. Run `python -m tools.asset_nav` followed by one query below.
Replace uppercase arguments and append `--help` for options.
**Omitting the command starts a build.**
Asset queries default to the installed game's stock assets. Use a full virtual package
path if a short name is ambiguous. Open a linked example only as needed.

Run the query directly. [Automatic refresh](catalog.md#automatic-refresh) prepares
the installed catalog and requested snapshots. The first request can take several
minutes. Concurrent requests wait for the same work. Register cooked containers
once per Steam build. Named `--run` package catalogs and explicit historical inputs stay manual.
The [PAK file index](examples/mods.md#pak-files) checks live archives independently.

The CLI starts a [shared local server](catalog.md#shared-query-server) on demand.
Use `server status` to check active requests. In a restricted shell, use
`python -m tools.asset_nav --direct QUERY ...` to run with the same freshness checks.

In combined lookups, `selectedTotal` counts matching rows from selected
projects or mods before limiting. Those rows come first. Check `total` and
`truncated` before ruling out stock sites. Some [MCP queries](maintenance.md#result-limits)
start with five rows per group. Increase `limit` or narrow the source package.

Check coverage, `gaps` and `stops`. If the catalog is unavailable,
stale or inconclusive, including zero matches, continue with [focused inspection](../voyage_tools/docs/asset-inspection.md)
and the relevant mod or game evidence. No rebuild is required for research. Verify runtime behavior separately.
The historical mods named in the [repository rule](../../docs/repository-hygiene-rule.md#repository-work)
are excluded from batch project indexing, default project and cooked-mod queries,
and game-update reviews. Select one by ID only for an explicit investigation.

## Saved projects

| Question | Query | Example |
| --- | --- | --- |
| Which source projects need indexing? | `projects` lists missing and stale snapshots, marked stubs and overlapping paths | [Coverage](examples/projects.md#coverage-and-stubs) |
| How do I read saved assets before a build? | Append `--project ID` to a query. AssetNav indexes saved files on demand | [Index a project](examples/projects.md#index-a-project) |
| Was a relocated parent taken from another game build? | Check `cookedParents` and `versionMismatch` in `projects` or `index-project ID` | [Cooked parents](examples/projects.md#relocated-cooked-parents) |
| Who references this package in source? | `project-users PACKAGE --depth 2` or repeat `--project ID` to trace selected projects together | [Source dependencies](examples/projects.md#follow-source-dependencies) |
| Did a path ship in this build? | `project-diff ID [COOKED_ID]` compares virtual package names with a cooked snapshot | [Inventory comparison](examples/projects.md#compare-package-inventories) |

## PAK files and registrations

Each CLI example follows `python -m tools.asset_nav`. The MCP column gives
the tool and its arguments.

| Question | MCP | CLI |
| --- | --- | --- |
| Which Unreal package contains this asset? | `find` `{"fragment":"VoyageHUD"}` | `find VoyageHUD` |
| Which archive ships this file? | `paks` `{"fragment":"AssetRegistry.bin","all_mods":true}` | `paks AssetRegistry.bin --all-mods` |
| Do mods ship the same file? | `paks` `{"conflicts":true}` | `paks --conflicts` or `paks --overrides` for stock replacements |
| Which INI declares a setting? | `pak_search` `{"key":"PrimaryAssetTypesToScan","format":"ini"}` | `pak-search --key PrimaryAssetTypesToScan --format ini` |
| Where is a JSON field or plugin setting? | `pak_search` `{"key":"FriendlyName","format":"plugin"}` | `pak-search --key FriendlyName --format plugin` or use `--format json` |
| Which key matches translated text? | `pak_search` `{"text":"Lazarus","culture":"en"}` | `pak-search Lazarus --culture en` |
| Is this cooked package registered? | `registry` `{"package":"DA_Macro_FillTasks","mod":"MoreMacros"}` | `registry --package DA_Macro_FillTasks --mod MoreMacros` |
| Who claims a primary ID? | `registry` `{"primary":"Item:DA_Ammo_Railgun_FullRod","mod":"Railgun"}` | `registry --primary Item:DA_Ammo_Railgun_FullRod --mod Railgun` |
| Do different assets claim one ID? | `registry` `{"conflicts":true}` | `registry --conflicts` |

- The three PAK queries search stock by default. Add `mod` or `all_mods`
  (`--mod ID` or `--all-mods`) for registered builds. Collision filters
  include all registered mods by default. For unbuilt content use
  [saved projects](#saved-projects). Check `missingSidecars` and `gaps`.
  A read error in `gaps` leaves that archive unchecked even when `total`
  is zero. For missing reader dependencies, check the [prepared Python
  environment](../voyage_tools/docs/release-build.md#python-builds) and retry with that interpreter.
- For [translations](examples/mods.md#search-pak-content), keep the file,
  namespace and key, then remove the culture filter to compare languages.
- For [registrations](examples/mods.md#asset-registrations), compare the
  registry owner (`mod`, null for stock) with `packageProviders`. A mod
  can replace a stock package without its own registry. Use `--full`
  for tags. Verify load order and discovery in game.

## Cooked mods

| Question | Query | Example |
| --- | --- | --- |
| Which mod builds are indexed, stale or in conflict? | `mods` lists containers, stock overrides, duplicate providers and direct cross-mod references | [Review](examples/mods.md#review-providers) |
| Does a cooked mod ship the right files and primary IDs? | Check file owners, translations and registry entries alongside stock | [PAK queries](#pak-files-and-registrations) |
| How do I include a PAK-only mod? | `index-pak ID FILE.pak` registers standalone or extra archives. Same-stem PAKs follow `index-mod` automatically | [Registration](examples/mods.md#pak-files) |
| Which mods might use a package? | `mod-users PACKAGE --depth 2` searches across indexed providers, including conflicting ones | [Consumers](examples/mods.md#review-providers) |
| How do I register a mod or change its paths? | `index-mod ID FILE.utoc` with all its cooked containers in one invocation | [Index a build](examples/mods.md#index-a-build) |
| How do I trace from mod to game? | Append `--mod ID` (repeatable) or `--all-mods` to an asset, Blueprint, reflection or view query | [Combined queries](examples/mods.md#query-a-selection) |

## Assets and instances

| Question | Query | Example |
| --- | --- | --- |
| Which package is it? | `find FRAGMENT`, then `view PACKAGE` for offline browsing | [Graph](examples/assets.md#stock-asset-graph) |
| Who could be affected by an override? | `users PACKAGE --depth 2` for consumers, `refs PACKAGE` for dependencies | [Consumers](examples/assets.md#stock-asset-graph) |
| Which field links two packages? | `path FROM TO`, then `evidence FROM TO` per hop. Check `unresolved PACKAGE` for missing targets. | [References](examples/assets.md#stock-asset-graph) |
| Which exports and properties exist? | `objects PACKAGE`, `props PACKAGE --object NAME`. For duplicate names, compare the candidates and use `--export N` | [Exports](examples/assets.md#stock-asset-properties) |
| Where does a stored value come from? | `get PACKAGE FIELD --cdo` for defaults, `get PACKAGE FIELD --object NAME` on the owner for instance overrides | [HUD vs full screen](examples/widgets.md#check-nested-widget-overrides) |
| Which assets use or override a value? | `search FIELD --value VALUE` or `search FIELD --overrides` | [Templates](examples/assets.md#stock-asset-properties) |
| How might I reach a widget instance? | `access ROOT_PACKAGE WIDGET_PACKAGE` | [Instance paths](examples/widgets.md#instance-access-paths) |

## Blueprint behavior

| Question | Query | Example |
| --- | --- | --- |
| What runs in an event or function? | `functions PACKAGE`, `logic PACKAGE FUNCTION`, `calls PACKAGE FUNCTION` | [Operations](examples/blueprints.md#blueprint-logic) |
| I only know a name. Where does it appear in Blueprint? | `callers FUNCTION`, `reads FIELD`, `writes FIELD`. Filter sources with `--package PACKAGE`. With a known owner, use [function-usage or field-usage](#reflection-and-native-code) | [Callers](examples/blueprints.md#blueprint-logic) |
| Is a handler passed through a helper? | `bindings EVENT_OR_HANDLER`. Check `propagation.routes` even when `handler` is null. | [Delegates](examples/blueprints.md#blueprint-delegate-arguments) |
| Can this event reach a target? | `calltree PACKAGE FUNCTION`, `callpath PACKAGE FUNCTION TARGET`. Select `--entry OFFSET` in shared event graphs. | [Call paths](examples/blueprints.md#blueprint-call-paths) |
| Why do callers get different results? | `arguments PACKAGE FUNCTION` on the callee for inputs and output destinations, then `origins PACKAGE FUNCTION SLOT` | [Arguments](examples/values.md#blueprint-arguments-and-local-values) |
| Which writes and branches reach a use? | `flow PACKAGE FUNCTION --at OFFSET`, `origins PACKAGE FUNCTION SLOT --at OFFSET` at the use site | [Branches](examples/values.md#blueprint-control-flow) |
| Where does a helper's result come from? | `origins PACKAGE FUNCTION SLOT --hops 2` | [Return values](examples/values.md#blueprint-values-and-effects-across-calls) |
| What else can the entry function change? | `effects PACKAGE FUNCTION`. Add `--target FIELD` to narrow indirect writes or delegate operations. | [Effects](examples/values.md#blueprint-values-and-effects-across-calls) |

## Reflection and native code

Before proposing a mod change, [trace the native behavior to an asset or a reflected call](../../docs/research-workflow-rule.md#native-behavior-in-asset-mods).
Empty Blueprint results do not rule out [native subscriptions](examples/native.md#when-a-blueprint-search-returns-no-bindings).

| Question | Query | Example |
| --- | --- | --- |
| Which class declares a field? | `lineage CLASS`, `fields CLASS --name FIELD` | [Inheritance](examples/native.md#reflected-classes-and-functions) |
| Why does this value revert? Should I call a setter instead? | `field-usage CLASS FIELD` separates owners. Check direct writes and `native.writerCallers`. For a candidate writer, run `function-usage OWNER METHOD` | [Anchor example](examples/native.md#field-usage-by-owner) |
| Who reads or overwrites a reflected property in native code? | `native-field CLASS FIELD` with optional `--access read` or `--access write`. Compare [Blueprint reads and writes](#blueprint-behavior) | [Native field accesses](examples/native.md#native-field-accesses) |
| Which fields does a reflected method access? | `native CLASS METHOD` → `results[].fieldAccesses`. Check `dispatch.fieldScan` for coverage | [Method and field lookup](examples/native.md#native-field-accesses) |
| Who owns a callback and what is its signature? | `method CALLBACK`, `methods CLASS --name CALLBACK` | [Reflection](examples/native.md#reflected-classes-and-functions) |
| Can my mod reuse this method? What else can it change? | `function-usage CLASS FUNCTION` for Blueprint and native callers, flags and direct effects. Add `--project ID` or `--mod ID` to check the mod's own calls. Use `--entry OFFSET` for ExecuteUbergraph | [Anchor and MoreMacros](examples/native.md#function-usage-by-owner) |
| What does a callback call and where is it registered? | `native CLASS CALLBACK`, `native-sites CALLBACK` | [Dispatch](examples/native.md#native-calls-and-subscriptions) |
| Which method adds or removes callbacks? | `native-sites CALLBACK` gives `functionContexts` by `functionRva`. For other operations in that method, check `native OWNER METHOD` → `results[].containedSites` | [Fabricator example](examples/native.md#find-the-enclosing-method) |
| Does a subscription use an argument or a stored object? | In `native OWNER METHOD`, compare each operation's `source`, `weakReference` and `event` | [Trace the source](examples/native.md#trace-the-event-source) |
| Who listens to this event? Could the handler have been removed? | `event-usage CLASS EVENT` compares Blueprint and native operations. Add `--project ID` or `--mod ID` for its sites first. Use `--package PACKAGE` to narrow Blueprint results | [Power and inventory](examples/native.md#event-usage-by-owner) |
| I only know the event name. Which owners should I check? | `bindings EVENT` and `native-sites EVENT --event`. Review tentative matches separately with `--candidate-event` | [Evidence](examples/native.md#read-the-evidence) |

## Updates and maintenance

| Question | Query | Example |
| --- | --- | --- |
| Which mods should I check first after an update? | `compare BEFORE [AFTER]` with retained catalogs. Check `compatibility.readErrors`, `directOverrides`, then `modReview` | [Triage](examples/updates.md#prioritize-cooked-mods) |
| How much of each mod could be checked? | In `compare`, check `compatibility.cookedSchemas` for `coverage`, `unreadable` and `unmapped` before interpreting zero matches | [Cooked coverage](examples/updates.md#check-cooked-schema-coverage) |
| Can an unchanged package use a changed schema? | `compare BEFORE [AFTER] --package NAME` and check `compatibility.schemas.stock` | [HUD and ScopeFix](examples/updates.md#trace-schema-changes-to-exports) |
| Did a class or struct change slots, types or parents? | `schema-diff BEFORE [AFTER] --type NAME` uses reviewed USMAPs without catalogs. Omit `--type` for all changes | [Layouts](examples/updates.md#compare-usmap-layouts) |
| Which stock exports may use a schema? | Add `--users` to `schema-diff` with retained catalogs for both Steam builds | [Export paths](examples/updates.md#trace-schema-changes-to-exports) |

- Use [`build`](catalog.md#stock-package-catalog) for manual maintenance and temporary runs.
  Check [coverage](catalog.md#read-coverage-and-diagnostics) and [native diagnostics](catalog.md#build-native-evidence)
  before retrying or [replacing it](catalog.md#replace-a-catalog).
- For direct [Python queries](maintenance.md#python-queries), use `describe()` and `execute(request)`.
  For changes to AssetNav itself, follow the [maintenance policy](maintenance.md#maintenance-policy).
