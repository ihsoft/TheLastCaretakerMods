# AssetNav implementation and tests

[AssetNav query index](AGENTS.md)

## Maintenance policy

AssetNav is in maintenance mode. Prioritize incorrect answers, missing
evidence that affects a mod decision, compatibility after game or reader
updates, and recurring problems with discovery or result size. Start with
the smallest reproducible query, its Steam build and the selected project
or cooked mod. Check coverage and compare the result with the underlying
asset or registration before changing the analysis.

Extend the tool when a concrete mod task justifies it. Follow the
[validation guidance](#validation) and keep static evidence separate from
runtime observations. After a game update, use the [comparison workflow](examples/updates.md#compare-steam-builds)
before deciding which readers or queries need attention.

## Implementation

| Responsibility | Owner |
| --- | --- |
| Stock inventory, strict export recovery and published reader identity | [Voyage Tools inspection](../voyage_tools/inspection.py) |
| Package entry point | [`__main__.py`](__main__.py) |
| Command line, JSON output and exit codes | [cli.py](cli.py) |
| Codex connection and MCP stdio transport | [project configuration](../../.codex/config.toml) and [mcp.py](mcp.py) |
| MCP tool schemas and query results | [mcp_tools.py](mcp_tools.py) |
| Shared client, startup coordination and progress | [shared.py](shared.py) |
| Local query workers, process lifetime and shutdown | [server.py](server.py) |
| Query definitions, typed input and discovery | [operations.py](operations.py) |
| Shared query execution and snapshot selection | [queries.py](queries.py) |
| Bounded pages and priority for selected packages | [selection.py](selection.py) |
| On-demand refresh, writer coordination and input rechecks | [refresh.py](refresh.py) |
| Source checks, schema upgrades, batches and publication | [catalog.py](catalog.py) |
| Cooked mod snapshots, provider conflicts and possible consumers | [mods.py](mods.py) |
| Mounted file inventories, explicit PAK registration and path collisions | [paks.py](paks.py) using the [Voyage Tools PAK reader](../voyage_tools/docs/asset-inspection.md#read-pak-files) |
| INI entries, structured JSON fields and localized PAK strings | [pak_content.py](pak_content.py) and [content queries](examples/mods.md#search-pak-content) |
| Cooked registry records, primary ID collisions and IoStore providers | [registry.py](registry.py) and [registration queries](examples/mods.md#asset-registrations) |
| Saved project inventories, freshness and cooked path comparisons | [projects.py](projects.py) |
| Loose UE 5.8 exports, object metadata and package header references | [editor.py](editor.py) |
| Temporary combined queries, ID remapping and package ownership | [overlay.py](overlay.py) |
| Cross-build evidence and local mod review | [compare.py](compare.py) and [impact.py](impact.py) |
| USMAP layouts, schema paths to exports and cooked mod review | [schemas.py](schemas.py) and [compatibility.py](compatibility.py) |
| Reference extraction, traversal and offline snapshots | [graph.py](graph.py) and [HTML template](graph.html) |
| Local fields, template resolution, effective values and search | [properties.py](properties.py) |
| Kismet expressions and binding declarations | [kismet.py](kismet.py) |
| Blueprint operation storage and lookup | [logic.py](logic.py) |
| Blueprint event entries, call receivers and traversal | [call_sites.py](call_sites.py) and [calls.py](calls.py) |
| Blueprint parameters, expressions and local definitions | [values.py](values.py) and [operands.py](operands.py) |
| Blueprint branches, saved continuations and reaching writes | [control.py](control.py) |
| Values, effects and branch checks across Blueprint calls | [interprocedural.py](interprocedural.py) and [conditions.py](conditions.py) |
| Blueprint handlers passed through function parameters | [blueprint_delegates.py](blueprint_delegates.py) |
| Class hierarchy, declaration storage and queries | [native.py](native.py) |
| Instance field candidates and UMG tree traversal | [access.py](access.py) |
| Win64 UE 5.8 registration tables and signatures | [registration.py](registration.py) |
| Native evidence, storage and queries | [behavior.py](behavior.py) |
| Registered field offsets, direct native reads and writes, and reverse lookup | [native_fields.py](native_fields.py) |
| Field identity, direct uses across Blueprint and native code, and callers of native writers | [field_usage.py](field_usage.py) |
| Function selection, reverse native calls and direct effects | [function_usage.py](function_usage.py) and [shared usage helpers](usage.py) |
| Multicast events, typed component bindings and native subscription evidence | [event_usage.py](event_usage.py) |
| Dispatch wrappers, direct transfers and calls | [dispatch.py](dispatch.py) |
| Native delegate sites, event fields and guards | [delegates.py](delegates.py) |
| Local register tracing for delegate arguments and reflected field accesses | [flow.py](flow.py) |

## Codex MCP

Codex loads the project configuration in a trusted checkout. The launcher
uses `python` on PATH and finds the Git root from the working directory.
Use a [supported Voyage Python environment](../voyage_tools/docs/release-build.md#python-builds).
The bridge uses the Python standard library. The underlying queries still
need their normal game and reader inputs.

- Run `codex mcp get assetnav --json` in this checkout to check registration.
  Verify the connection in the affected chat with an actual MCP call, such
  as `projects` with a saved project ID. The [CLI](AGENTS.md) can keep work
  moving while MCP is unavailable. The standalone stdio entry point from
  the root is `python -B -m tools.asset_nav.mcp`.
- Tool discovery uses [the query declarations](operations.py) without
  launching a worker. Only queries are exposed. Keep manual builds, container
  registration and server controls in the CLI. Queries can refresh local
  catalogs and `view` writes an HTML snapshot.
- The first query connects to the [shared server](catalog.md#shared-query-server).
  A pre-dispatch connection failure allows local execution. The tool timeout
  is 900 seconds to accommodate a full rebuild. A supplied MCP progress token
  receives progress messages. Cancelling a call suppresses later responses
  for that call while shared work can finish for other clients.
- Check `isError` before using a result. The text block contains the JSON
  result on success. Clients supporting `structuredContent` also receive the
  same object directly. An empty result still needs the usual coverage checks.

### Missing tools in an existing chat

An already loaded session can miss a newly registered server even when a
fresh session in the same checkout has all tools. Distinguish two outcomes.

- **Live refresh.** A client connected to the [owning Codex app server](https://learn.chatgpt.com/docs/app-server#api-overview)
  can request `config/mcpServer/reload` for loaded threads. Starting a separate
  app server only refreshes its own threads. If the desktop client exposes
  no refresh action, leave the session intact and report the limitation.
- **Recovery by replacing the session.** In a regular checkout, archiving
  an idle chat, restoring it and resuming it can recover MCP without
  restarting Codex. This preserves the chat ID and saved history but unloads
  the running session. Do this only with explicit approval for that chat.
  Check for descendant chats and [managed worktrees](https://learn.chatgpt.com/docs/environments/git-worktrees)
  first. Archiving can affect both.

After either operation, repeat the MCP call in the affected chat. Record
whether the original session stayed loaded. A successful CLI query or a
tool listing alone cannot verify recovery.

## Result limits

The MCP tools `bindings`, `callers`, `reads`, `writes`, `arguments`, `effects`,
`field_usage`, `function_usage` and `event_usage` default to five rows per
group. Use `limit: 20` to request the usual CLI and Python page size. A
row can contain nested evidence. Check truncation at each level.

For combined queries, `selectedTotal` counts matches from selected packages
within a group. These matches precede stock rows, preserving order within
each group. `total` covers both sources. A selected package can shadow a
stock package, so query stock separately to inspect the original.

- `find`, `users` and `refs` rank the package found. Compare `depth` for
  graph distance. The shortest path and its hop order stay unchanged.
- `search` ranks the package containing the object, even for an inherited
  value. For code, the operation or incoming caller determines the package.
  Check this distinction when a mod passes a handler to a stock helper.
- Blueprint lookups and the three usage queries apply priority to
  cross-package matches. Local statement order, call chains, native
  evidence and template chains retain their original order.

## Python queries

From the repository's Python environment, import the package and pass one
dictionary per query. Use `describe()` to discover operations and their
parameters without opening the game or a catalog.

```python
from tools.asset_nav import describe, execute

options = describe()["users"]["parameters"]
result = execute({"op": "users", "asset": "BP_VoyageTaskListWidget", "depth": 2})
layout = execute({"op": "schema-diff", "before": "27024100", "after": "27464364",
                  "type": "VoyageItemDropVariation"})
```

Use the operation name as written in the CLI. Use named fields for positional
arguments and underscores for options such as `caller_package`. Pass integers
and booleans directly, Steam IDs as strings and repeatable selectors as one
ID or a list. Members of the same `exclusiveGroup` are alternatives.

`execute` returns the query result as a dictionary. Check coverage, truncation
and `excludedStale` as for CLI results. Each call closes its own database
connections. Invalid requests raise `ValueError`. Source checks, I/O and
database errors propagate to the caller. The caller owns error presentation.
Installed queries use the same [automatic refresh](catalog.md#automatic-refresh)
as the CLI. Pass `execute(request, progress=callback)` to receive progress
strings during refresh. The default is silent. Only the CLI sends progress
to stderr. The API requires an explicit `op` and excludes `build`, `index-mod`,
`index-pak` and `index-project`. The `view` operation writes the usual temporary HTML file.

## Shared Python client

The package-level `execute` runs in the caller's process. For the same
server used by the CLI, use the shared client with the same request fields.

```python
from tools.asset_nav import shared

result = shared.execute({"op": "projects", "project": "CaretakerGPS"})
status = shared.control("status")
```

Only validated queries can start a worker. Keep [server controls](catalog.md#shared-query-server)
separate from query input. `shared.execute` accepts `progress=callback` and
returns decoded JSON. A `shared.NotConnected` failure is safe to handle by
running locally. Other `shared.Unavailable` failures can follow dispatch.
Query errors propagate as `ValueError`. The startup deadline applies to
launching the worker. A full rebuild may take several minutes.

The transport carries JSON byte messages over an authenticated local named
pipe on Windows or a Unix domain socket. Requests are limited to 1 MiB.
Treat `Tmp/tools/AssetNav/server/endpoint.json` as private session data.
For startup failures check `startup.log` in the same directory. The worker
checks file sizes and modification times for the query code and published
reader manifest before dispatch. A change retires the worker, allowing the
client to reconnect before the query runs.

## Validation

For a new query, start with a real mod decision. Run the existing lookup
and the proposed one on the same inputs. Identify the missed evidence,
false match or manual steps the new query removes. If the existing result
already answers the question, improve the route to it first.

Check discovery from the mod author's starting point. Verify that an agent
can choose, run and interpret the query using only the [query index](AGENTS.md),
public help and examples. Link from the related MCP tool. Check the CLI
fallback when a chat exposes only some tools. For a new public entry point,
update the [tool catalog](../docs/tool-catalog.md). Exercise the route on a saved project or cooked mod when
scope matters. A successful tool listing verifies availability. Actual use
needs evidence from a mod task.

Keep game-specific behavior in the repository. Follow the
[toolchain maintenance guide](../voyage_tools/docs/toolchain-maintenance.md) for reader updates.
Run the package tests from the repository root. The second command checks
the shared reader that supplies the index.

```powershell
python -m unittest discover -s tools/asset_nav/tests -t .
python -m unittest tools.voyage_tools.tests.test_inspection
```

After a change to stored data, compare an isolated `--run` with the active
catalog on matching inputs. Check coverage, individual reference fields
and the [nested widget example](examples/widgets.md#check-nested-widget-overrides)
before replacing the active index.
