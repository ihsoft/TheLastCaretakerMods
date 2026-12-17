# Mod setup and Unreal project ownership

Use this setup when creating or unifying a mod that maintains Unreal assets.
The [new-mod workflow](new-mod-rule.md) owns the earlier, implementation-free
skeleton. The layout and command conventions below are the target for new
implementations and explicit migrations; they do not assert that every existing
mod already implements the same interface. Until migrated, use its documented
public commands.

The recommended development workflow is a maintained Unreal project with BPT
for Blueprint authoring. In this workflow, the project is the source of truth
and contains all asset content that will enter the mod
release: Blueprints, models, textures, materials, and every other shipped asset.
The release producer cooks and packages that project content. The project is a
maintained source asset store, not disposable output recreated on every build.

GLB files retained for model review/editing are synchronized copies of the
maintained project model, not independent release sources. Keep an owned copy
consistent with accepted changes to the model content it represents; engine-only
materials, collision and gameplay bindings remain project contracts. Review a
changed model visually in addition to structural checks. The shared
[GLB preview](../tools/glb-tools.md) uses Blender and shows the supplied GLB;
it does not establish agreement with the project or runtime rendering.

An explicit request to replace a model from a particular GLB authorizes a focused
project edit: import the selected content into a working copy, review the model
and its bindings, then accept the saved assets and corresponding review copies.
Use the shared [complete GLB importer](../tools/unreal-glb-import.md) for rigid
assemblies: preserve the hierarchy, pivots and mesh instances, then wire the
consumer's moving-part roles and behavior in the project. Importing geometry
does not supply gameplay logic or authorize replacing an existing gameplay actor.
Do not infer replacement from a changed external file or automate a rare model
replacement as part of building. Ordinary builds consume saved project content
and must not require a GLB they do not read. Focused source-update tools remain
appropriate for recurring operations with a real consumer. Non-asset release
files such as configuration and documentation retain their own ownership.

Images and audio are maintained as project assets and edited through Unreal
Editor. For an agent-assisted file replacement, use the shared
[resource authoring tool](../tools/unreal-resources.md) on a working copy, then
review and accept the saved assets. Export previews or editing copies from the
current project when needed. Do not retain parallel PNG/WAV files solely to feed
a build or regenerate an asset that is already maintained in the project.

Use [BlueprintText (BPT)](../tools/blueprint-workspace.md#source-of-truth-and-git)
as the bidirectional editing and preview interface for Blueprints. Commit saved
Unreal assets; keep BPT JSON in temporary workspaces. Saved assets must not
depend on BPT node classes or a required BPT plugin in the maintained project.
Prepare required resources, parents and native dependencies before graph work.
Do not introduce a per-mod C++ graph builder for routine Blueprint authoring.
A procedural step is appropriate only when the supported declarative format
cannot express the required state or would be disproportionately complex;
keep that exception bounded and explicit.

## Standard mod layout

Use the mod directory name as the stable technical identifier in script names
and `Tmp/<Mod>/`. A display name may contain spaces without changing that identity.
Create optional paths only for actual inputs or supported operations; do not
create empty folders or placeholder scripts to complete the table.

| Path below `mods/<Mod>/` | Owner and applicability |
| --- | --- |
| `AGENTS.md`, `ARCHITECTURE.md`, `BUILD.md`, `README.md` | The four [document roles](repository-documentation-rule.md); document local contracts and commands without copying shared rules. |
| `CHANGELOG.md`, `version.txt` | Player-facing notes and latest finalized version under the [release workflow](release-and-installation-rule.md). |
| `Project/Voyage.uproject` | Maintained project descriptor. |
| `Project/Content/` | Saved release assets and required editor dependencies; distinguish their package ownership explicitly. |
| `Project/Config/` | Deliberately maintained project configuration, when needed. |
| `Project/EditorSupport.json`, `Project/EditorSupport/` | Native editor dependencies, when needed; use the [shared dependency declaration](../tools/unreal-editor-support.md#prepare-declared-project-dependencies). |
| `Assets/` | Review/editing copies, external authoring inputs and distributable files such as `<Mod>.ini`; saved Unreal assets belong in `Project/Content/`. |
| `Settings/` | Settings schemas, bindings or focused template checks when the configuration requires them. |
| `Build/` | Necessary separate packaging inputs and justified local adapters, checks or explicit source-update commands under [shared mechanics](#shared-mechanics-and-mod-owned-contracts); never build output. |
| `slideshow/` | Publication media, when available. |
| `game-build.json` | Accepted source-build pin when a game-bound contract requires it; provenance and update handling remain with the [game-derived data rule](game-derived-data-rule.md). |

For Voyage Tools producers, the build script lives at the mod root and names
the maintained project. Keep asset definitions, references and metadata that
authors can inspect in Unreal Editor in that project. Declare each mod-specific
operation before or after cook in the script, such as preparing a stock input
or packaging the cooked registry as a content plugin. The shared API creates
working copies, validates declared settings and packages the release. Editor
checks belong to the project and run through the shared runner. The shared
installer consumes the release manifest. Ignore rules belong to the owning mod or project under the
[repository hygiene rule](repository-hygiene-rule.md).

This layout assigns a home to necessary files; it does not justify creating
them. Keep ordinary short parameters of a shared operation beside its call.
Project-backed producers discover their release assets from the project.
Extract data into a
separate file when an independent consumer, a required file format, or the
volume and complexity of the data makes that separation useful. Avoid adding
file loading and another maintained input merely to shorten the script.
Create `Build/` only for such inputs or justified additional operations;
association with building alone is insufficient.

Virtual package paths are a separate contract from this filesystem layout.
Use `/Game/Mods/<Mod>/` for ordinary owned content, but preserve stock-reference
identities and any native discovery roots required by an asset consumer. An
on-disk reorganization must not silently rename runtime packages, classes or
saved-state identities. The release inventory must exclude editor support,
stock stand-ins and test-only assets.

## Public command conventions

Use the [Python build API](../tools/release-build.md#python-builds) for migrated
mods. Build arguments express choices the mod owns. Keep local tool and game
paths in the checkout configuration. Use the [test scope rule](testing-rule.md)
to decide which project-specific checks to retain. The table and switches below
describe existing PowerShell producers. `BUILD.md` records each mod's public interface.

| Entry point | Contract |
| --- | --- |
| `New-<Mod>ProjectCopy.ps1 -Destination <path>` | Copy maintained inputs to a fresh working project below `Tmp/<Mod>/`, including intended uncommitted source. Return the copied `.uproject` path. Do not launch Unreal. |
| `Build-<Mod>.ps1` | Produce and validate one candidate from a disposable copy. Return `status: built`, `archivePath`, `releaseManifestPath` and `validationSummaryPath`. Do not install by default. |
| `Test-<Mod>.ps1` | Run the mod's supported automated checks, creating a disposable project only for checks that need Unreal. Return `status: passed` and `reportPath`, with coverage and limitations in the report. Do not cook a release or install it as an implicit test step. |
| `Install-<Mod>.ps1 -ReleaseManifest <path>` | Supply the mod identity, INI archive entry and necessary local restrictions to the shared installer. Install the supplied candidate without rebuilding; shared tools own copying, readback and rollback. For a standard container-only payload, use the shared installer directly. |

Build and test accept `-OutputRoot` for a fresh run directory anywhere below
`Tmp/<Mod>/`; omission allocates one automatically. Engine-consuming entry points
accept `-EngineRoot`; operations that inspect or install the game accept
`-GameRoot`. Build exposes `-AllowDirtySource` and, when a source-build pin is
used, `-IgnorePinnedGameVersion`; installation forwards the applicable dirty
candidate policy. These flags retain the meanings in the shared release workflow.
Local installation defaults must be overridable; do not bake a particular
workstation path into the shared setup.

Engine-consuming public commands enter the shared Unreal queue for their whole
operation; callers do not choose a shell or add another queue wrapper. Document
Python commands with their direct invocation and PowerShell commands with the
[shared launcher](../tools/powershell-execution.md).

Return one compact structured success result, with detailed diagnostics in the
run directory. Missing or failed required reports fail the command rather than
yielding a success result. Keep the common path field names even when adding
mod-specific fields. Test implementations may use different languages or engine
entry points without changing the public test interface.

A convenience `Build -Install` may call the same installation implementation
after building; it must not be the only way to install an existing candidate.
Source-update commands, when needed, live in `Build/Update-<Mod><Subject>.ps1`
and remain explicit authoring operations, separate from build and test. Invoke
them directly; do not add root-level forwarding wrappers. Each command owns its
parameters and enters the shared Unreal queue when it uses the engine.

## Shared mechanics and mod-owned contracts

Mod build entry points primarily compose standard shared operations, supplying
the mod's inputs and required checks. Reusable execution belongs in shared
tools. Do not copy another mod's producer or project-copy implementation as a
template. Reuse the existing public tools for BPT and dependency preparation,
the Unreal queue, game/mapping resolution, container verification, archive
creation and release installation. Find the supported entry point through the
[tool index](../tools/tool-index.md).

When a mod needs custom asset manipulation outside a supported public tool,
first assess the missing capability in the shared tool. Prefer a bounded
extension that lets this and future mods use the same workflow, with mod-specific
choices supplied as data. One concrete consumer is enough to justify evaluating
an extension; do not wait for several mods to duplicate the workaround.
A shared implementation is the preferred outcome, not an unconditional
requirement. Any additional mod-local build operation needs a concrete reason:
its contract is specific to that mod or sharing it would add disproportionate
complexity. State that reason in the mod's architecture. Do not turn a one-off
experiment into a general framework.

Use [Voyage Tools](../tools/release-build.md#maintained-unreal-projects)
or the [legacy PowerShell pipeline](../tools/mod-setup.md#shared-mod-pipeline) for
working copies, run paths, editor-test orchestration, cook, container packaging,
explicit source-update acceptance and cleanup. Keep path containment, linked-path
rejection, source selection and failure evidence there rather than in per-mod
copies; keep mod entry points thin. One mod-owned release inventory drives cook,
staging and container verification. The shared cook prepares declared native
support and any tools needed to discover assets, including BPT when used.
Keep dependency setup and module-load checks in the shared pipeline.
Required project declarations remain maintained inputs. The Python project
cooker owns [the package format](voyage-cooked-asset-toolchain-knowledge.md#unversioned-headers-with-tagged-properties)
for the whole inventory. Only the legacy PowerShell interface accepts a
per-package serialization selection. Keep this decision out of new producers.
A required cooked-asset conversion may sit between the shared cook and container
stages. Game script-object metadata and large-inventory transport also belong to
the shared tools, rather than per-mod extraction or native cook adapters.
Document reusable options in the tool guide and each mod's reasons in its
architecture. The skeleton tool still creates only the minimal mod skeleton,
not an implemented project or complete producer.

The mod still owns its package inventory, runtime entry identity, settings
policy, native mirrors, behavioral assertions and any required serialization
adapter. Keep those as data or focused code consumed by the shared mechanism.
Use `EditorSupport.json` for supported native dependency declarations rather
than inventing another loader. Do not force every mod to use DML, a flat settings
schema, a native commandlet or a particular cook profile. A real consumer
contract justifies such differences; copied orchestration does not.

## Project layout and temporary data

Keep project-owned inputs under `Project/`, separate from mod-level documents,
release scripts and packaging inputs. Existing flat layouts require an explicit
migration that updates their consumers.

The maintained project contains repository source. Deliberately authored
reusable test assets also belong in source,
with a test-only package boundary that excludes them from the release.
The fact that an asset or configuration file was written by an editor does not
make it temporary; its role in the maintained project determines ownership.

Keep `Content/` and `Config/` source-only. Do not hide per-run fixtures, temporary
INI files or incidental editor settings there with Git exclusions. Required
configuration belongs in version control. Within the maintained project, only
`Intermediate/` may serve as an explicitly temporary, Git-ignored directory;
do not accumulate other generated directories beside the sources.

Run tests and builds against disposable copies of the maintained project under
the owning mod's `Tmp/<Mod>/` directory. Copy current source inputs, including
intended uncommitted changes, rather than regenerating assets or copying stale
execution output. Prepare plugins and run Unreal in the copy, so caches, logs,
generated configuration, test fixtures and cook output stay outside the source
project. Test and build runs must not write results back into the source project.
Test code and reusable fixtures remain repository data; data created by a test
run belongs to that run.

Use a working copy for interactive Unreal/BPT authoring as well: directly
opening the maintained project in Unreal recreates standard generated folders.
Before accepting authoring changes, check for concurrent source edits and review
the exact changes. Transfer only intentionally changed saved assets and
deliberately authored configuration or other source files. Never copy
the whole working project back. A working copy is not a second source of truth.

Refreshing game-derived project inputs is a source-update stage. For manual
updates, review and accept the refreshed assets, owned patches and provenance
before taking the build copy. For imports declared in the
[Python producer](../tools/release-build.md#maintained-unreal-projects),
stage the inputs in a disposable copy and validate the result before
acceptance. This includes checking the packed inheritance chain for a
[read-only cooked parent](../tools/release-build.md#inheriting-a-cooked-game-blueprint)
and comparing refreshed [DataAssets](../tools/release-build.md#importing-editable-stock-dataassets)
against the declared edits. Check for concurrent changes before accepting
each source update. Keep its generated declarations and provenance with the
inputs they describe. Preserve the previous inputs if their validation fails.
Never copy incidental cook output into the maintained project.
Accepting a source update does not itself authorize a commit or establish gameplay.

Follow the [generated-output lifecycle](artifact-lifecycle-rule.md) for cleanup
and failure evidence. Keep concrete copy, test, build and authoring commands in
the owning mod or tool guide; do not duplicate them in this rule.

## Shared Unreal execution

Agents share one Unreal execution resource across projects. Reserve the
[Unreal queue](../tools/unreal-coordination.md) before an engine build, commandlet,
cook, or editor session. BPT engine entry points reserve it automatically;
wrap other producers with `tools/Invoke-UnrealQueued.ps1`. Keep the reservation
through the whole operation, including subprocess gaps, validation and rollback.
Do not launch background engine children that outlive the reserved operation.

Contention is normal: let the script wait in its queue rather than treating a
busy engine as task failure, retrying commands, or asking another agent to stop.
Continue independent work while the queued process waits. Do not delete locks,
bypass the queue, or cancel somebody else's editor. An editor opened outside
the queue is observed as busy until its owner closes it; the queue cannot
prevent a human or an old tool from launching another uncoordinated process.
Warn the user before queuing an engine launch. Never close their editor without
authorization. Process-detection errors remain errors, not permission to run.

This reservation does not grant ownership of another task's source files.
Keep independent working directories and coordinate shared edits separately.
Same-workspace conflicts and changed-asset checks remain binding.

The [game-derived data rule](game-derived-data-rule.md) governs provenance and
Git eligibility for maintained game-derived project assets and compilation
stubs. Retain required source assets in the project, with bounded refresh or
revalidation, rather than treating all project content as disposable extraction
output. Keep intermediate dumps ignored and exclude editor-only placeholders
from the release payload.

## Unifying an existing mod

First identify its actual source inputs, public callers, release inventory and
runtime identities. Map them to the layout and operations above. Migrate one
coherent operation at a time: replace duplicated mechanics with a shared owner,
update callers and `BUILD.md`, and remove the superseded path once consumers
have moved. Keep only necessary temporary compatibility adapters, with their
remaining callers identified in the migration work; do not leave two canonical
producers. Do not copy implementation from a named mod as the normative design.

Choose acceptance at the changed boundary under the
[test scope rule](testing-rule.md): copy and path rejection for a copy helper,
actual suites and report failures for a test runner, package inventory and
archive/manifest checks for a producer, and preservation/recovery for an
installer. These are acceptance boundaries, not a requirement to create a
permanent test for every migration or repeat shared-tool suites in each mod.
Preserve editor-only exclusions and the source/working-copy boundary.
Changing behavior, runtime identity or serialization also requires the applicable
game acceptance. A filename-only change does not itself require a new game test.

Pre-migration implementations and their temporary constraints belong in the
owning mod's documentation, not in shared rules as alternative development
patterns. Migration to the recommended workflow is explicit, scoped work:
establish the maintained project, preserve required dependencies, and replace
destructive regeneration of authored assets. A documentation change alone
does not migrate a mod.
