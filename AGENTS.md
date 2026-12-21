# Repository index

If a request falls outside this chat's task, [confirm the intended chat and
scope](docs/repository-hygiene-rule.md#chat-scope) before starting work on it.

For a mod task, open its `mods/<Mod>/AGENTS.md` first. Follow
its binding rules, then choose documents for the actual task. Read architecture
when behavior, implementation or game contracts matter. For a routine build,
run the command in the mod index under the [candidate rules](docs/release-and-installation-rule.md#game-update-and-candidate-builds).
When no mod exists yet, start with the new-mod workflow below.

Shared `docs/` contains repository-wide rules and reusable knowledge. A
`-rule.md` file constrains work; follow it or raise a conflict with the user.
A `-knowledge.md` file records useful findings about the game, engine, or
established repository methods. Recheck it when evidence disagrees. Choose
the relevant links below by the task at hand;
do not load every document just because it is indexed here.

## Stock game research with AssetNav

When a mod decision depends on the installed game, use the
[AssetNav query index](tools/asset_nav/AGENTS.md) to choose a focused check.
Prefer the `assetnav` MCP tools when available. Query names use underscores
in MCP, for example `native_sites`. If a tool is missing, use the CLI
from the same index and continue the investigation. For mod work use
these public interfaces and their help. Reserve AssetNav source and
database inspection for maintenance of AssetNav itself.

- Before overriding a shared asset, check [consumers and instance overrides](tools/asset_nav/AGENTS.md#assets-and-instances)
  with `users` and `get`. For UI, identify the owning widget and instance.
- During development, use [saved projects](tools/asset_nav/AGENTS.md#saved-projects)
  with `--project ID` or `project-users`, even before a mod builds. Check
  `projects` for stale inputs and marked stubs. A project path alone cannot prove a release conflict.
- For [cooked mods](tools/asset_nav/AGENTS.md#cooked-mods), check `mods` for coverage and
  conflicts, then `mod-users` for possible consumers. Add `--mod ID` to trace
  a specific build alongside stock. Verify the actual containers and load order separately.
- For [packaged files and asset registration](tools/asset_nav/AGENTS.md#pak-files-and-registrations),
  use `paks` for file owners and collisions, `pak_search` for settings and
  translations, and `registry` for missing or duplicate primary IDs.
- To locate [Blueprint behavior](tools/asset_nav/AGENTS.md#blueprint-behavior),
  trace callers, field reads and writes. Before relying on a helper, check
  arguments, result `origins`, indirect `effects`, event entry and branches.
- When a value reverts or an edit has no effect, check [field-usage](tools/asset_nav/AGENTS.md#reflection-and-native-code)
  on the owner. A native writer may reveal a method the mod can call.
- Before reusing a method or triggering a refresh, check [function-usage](tools/asset_nav/AGENTS.md#reflection-and-native-code)
  for existing callers, signature, flags and side effects. For a widget, use
  `access` to locate a candidate receiver and verify the live instance separately.
- For missing or duplicate notifications, use [event-usage](tools/asset_nav/AGENTS.md#reflection-and-native-code)
  on the event owner to compare subscriptions and removals. With only a handler name,
  check `bindings` and `native-sites` even when Blueprint search is empty. Verify delivery in game.
- After a game update, [compare packages and USMAP layouts](tools/asset_nav/AGENTS.md#updates-and-maintenance).
  Check cooked read errors and direct overrides first. Even an unchanged package
  can use a changed parent or embedded struct. Verify the affected mod sources.

If the catalog is missing, stale or inconclusive, including zero matches,
continue with [focused inspection](tools/voyage_tools/docs/asset-inspection.md) and relevant
mod or game evidence. A missing link cannot rule out a dependency. Research can proceed
without building the catalog.

## Repository and process rules

- [Documentation ownership](docs/repository-documentation-rule.md): what belongs
  where when editing guidance; consistency, duplication, index/link design,
  and applicability across game updates.
- [Starting a new mod](docs/new-mod-rule.md): find related game knowledge and
  create a minimal, honest mod directory before selecting an implementation.
- [Mod setup and Unreal project ownership](docs/unreal-project-rule.md): standard
  folders and public commands when creating or unifying a mod; source ownership,
  working copies and the shared Unreal queue.
- [BlueprintText](tools/BlueprintText/docs/blueprint-workspace.md): bidirectional Blueprint editing
  through temporary JSON, with native assets and visual review.
- [BPT specialist decisions](docs/blueprint-text-maintenance-rule.md): shared
  BPT ownership, evidence-based proposal review and tool-maintenance criteria.
- [Research workflow](docs/research-workflow-rule.md): investigate, record
  evidence, maintain a large-task backlog, and coordinate optional checkpoints.
- [Generated-output lifecycle](docs/artifact-lifecycle-rule.md): choose `Tmp/`
  or retained `artifacts/`, including cleanup after a failed run.
- [Release and installation](docs/release-and-installation-rule.md): finalize
  a local release, confirm publication, install a candidate, or roll back.
- [Game-derived data](docs/game-derived-data-rule.md): mappings, exact source
  provenance, public tools, and build validation boundaries.
- [Cooked-asset toolchain rules](docs/voyage-cooked-asset-toolchain-rule.md):
  tool use, LogicMod installation, and validation levels.
- [Game experiments](docs/game-experiment-rule.md): live-game safety and
  evidence needed before accepting behavior.
- [Test scope](docs/testing-rule.md): decide which tests to retain or run,
  distinguish operation validation from regression coverage, and avoid
  duplicating shared-tool checks in mods.
- [Error handling](docs/error-handling-rule.md): defined outcomes and recovery
  from failures in mods and tools.
- [Repository hygiene](docs/repository-hygiene-rule.md): language and structure
  for new scripts, Git coordination, historical mod exclusions, source
  conventions, and cleanup boundaries.
- [Hash usage](docs/hash-usage-rule.md): the closed set of justified digest
  uses and the default prohibition on hash-based provenance and preflights.
- [Agent work measurement](docs/agent-work-measurement-rule.md): optional
  diagnostics when the user asks for resource accounting.
- [Vehicle and HUD rules](docs/vehicle-and-hud-rule.md): shared implementation
  boundaries for lifecycle, input, and presentation.

## Reusable knowledge

- [Farming fruit lifecycle](docs/farming-fruit-lifecycle-knowledge.md): fruit
  registration versus attachment, growth obstruction, ripening and removal state.
- [Runtime resource socket control](docs/module-socket-runtime-control-knowledge.md):
  per-port limits, direction changes, network notifications and state preservation.
- [Boat resource sockets](docs/boat-resource-socket-architecture-knowledge.md):
  power and Diesel connectors, registration, and hover-card data flow.
- [Mooring cables and sockets](docs/mooring-cable-and-socket-knowledge.md):
  Hook versus Mooring assets, connection events, native disconnect, and saved
  endpoint identity; vehicle-specific consumer boundaries.
- [Gameplay observations](docs/gameplay-observations-knowledge.md): measured
  resource units and balancing values.
- [Game Updates and versions](docs/game-update-versions-knowledge.md): map
  Update labels to `Voyage.exe` versions and distinguish them from Steam IDs.
- [Surface normals](docs/modeling-surface-normals-knowledge.md): geometric
  orientation, shading exceptions, and useful checks.
- [StaticMesh cooking and validation](docs/static-mesh-cooking-knowledge.md):
  independent ordinary, Nanite, fallback, and ray-tracing representations;
  evidence levels and consumer-owned quality policy.
- [Research pitfalls](docs/research-pitfalls-knowledge.md): observed failures
  and misleading approaches worth avoiding or rechecking.
- [Runtime INI configuration](docs/runtime-configuration-patterns-knowledge.md):
  a repeatable settings recipe, session-once versus entry reload, and
  installation of user-edited files.
- [Vortex release archives](docs/vortex-release-archive-knowledge.md): ZIP
  layouts for plain patches, extra files, content plugins, and LogicMods;
  read when defining or changing a package layout, or diagnosing unexpected
  packaging or Vortex deployment. A routine successful public producer supplies
  the structural ZIP result without a separate layout review.
- [Nexus publication](docs/nexus-publication-knowledge.md): maintain a mod's
  page texts and settings, publish retained releases, plan branch changes
  and recover interrupted uploads.
- [Vehicle and HUD patterns](docs/vehicle-and-hud-modding-patterns-knowledge.md):
  actor lifecycle, map displays and overlays, action-card layout, and nested UI opacity.
- [Stock HUD message cards](docs/voyage-hud-messages-knowledge.md): display
  temporary text through the existing UI; message fields, readiness, throttling
  and editor declaration boundaries.
- [Cooked-asset toolchain knowledge](docs/voyage-cooked-asset-toolchain-knowledge.md):
  serialization, registries, LogicMod discovery, and known format boundaries.
- [Built-in Voyage mod support](docs/voyage-mod-api-knowledge.md):
  disabled by default, launch requirements, manifest tiers, registry scope,
  Blueprint entry points and quest persistence.
- [Input integration](docs/voyage-input-integration-knowledge.md): stock action
  identity, mappings, device settings, and hint ownership.
- [Macro editor and execution](docs/voyage-macros-knowledge.md): catalogue
  registration, action-specific rows, input slots and native dispatch limits.
- [Item fabrication and pickup](docs/voyage-item-fabrication-and-pickup-knowledge.md):
  item serialization, inventories, crafting, and transfer behavior.
- [Scanning, research and recipe unlocks](docs/voyage-scanning-and-recipe-unlocks-knowledge.md):
  scanner completion, direct Vault recipes versus component grants, and runtime
  eligibility changes for existing technologies without asset overrides.

## Entry points outside shared docs

- [Tool index](tools/AGENTS.md) routes tasks to focused public guides. Use
  the documented interface first. In scripts import the Python API. Reserve
  source and tests for tool maintenance, gaps and unexpected results.
- [Shared tool dependency map](tools/graph/docs/graphify.md): before replacing or removing
  a shared tool API or mechanism, check direct and indirect consumers with
  `python -B -m tools.graph`. Analysis can use the incremental cache in
  `Tmp/`. For strictly read-only work add `--read-only` before the lookup.
  Check current sources for stale, missing or inconclusive results.
- [Voyage save inspection](tools/saves/docs/voyage-save.md): find actor IDs in a world
  `.sav`, compare records and replacement links, or unpack GVAS.
- [Git coordination](tools/repository/docs/repository-git-coordination.md): required semaphore
  and exact-path commit wrapper for Git mutations.
- [Artifact families](artifacts/ARTIFACT-FAMILIES.md): owners and consumers of
  retained ignored output; read it and local `AGENTS.md` for new families or
  manual retained-output changes. A standard release retained through the
  public installer follows the release workflow.
- [Mapping registry](mappings/Voyage/): reviewed `.usmap` entries and their
  versioned manifests; resolution is owned by the tool index.
