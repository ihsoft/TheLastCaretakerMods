# Starting a new mod

Use this workflow when a feature request has no owning mod directory yet. The
request describes a goal, not an established game contract or implementation.

## Find the starting facts

Read the [repository index](../AGENTS.md). Follow only the shared knowledge
relevant to the requested behavior, then search existing mod indexes and
architecture for related objects or mechanics. A mod-local finding can identify
a useful stock object, but its implementation is an example, not a requirement
for the new mod. Record the exact owner and applicability of any reused fact.
If the stock owner is unclear, use the
[AssetNav query index](../tools/asset_nav/AGENTS.md) to work from
a known asset, field, event or function. Investigate how to achieve the
requested behavior only after identifying the object that owns it.
Do not invent a game-build pin or choose an Unreal project,
loader, override, or producer from the feature description alone.

## Create the minimal directory

Once the mod has a name and one-sentence goal, call the public
[`python -B -m tools.voyage_tools new-mod`](../tools/docs/mod-setup.md#new-mod-skeleton) entry point. It
creates `mods/<Mod>/` with only:

- `AGENTS.md`: a short index to the repository index and local architecture.
  Add links when real mod-specific documents appear.
- `ARCHITECTURE.md`: the goal and an explicit statement that no implementation
  or game contract has been established yet. Keep intermediate findings in the
  working context or an ignored backlog. Replace the initial statement with
  the accepted design and its known boundaries after the requested result and
  required acceptance checks pass, following the research workflow below.
- `README.md`: a short folder label, marked planned until the mod works. Add
  the command-line candidate build command when a public producer exists.
- `version.txt`: `0` until the first numbered release is finalized.
- `CHANGELOG.md`: an empty `Next` section for future player-facing release
  notes; it is publication input and never part of the release ZIP.

When preparing a Nexus page, start the [mod's page texts](nexus-publication-knowledge.md#mod-owned-page-files)
from the shared template. A draft can exist before the mod has a published
page. Leave publication settings out of the initial scaffold. After the first
manual publication, [register the mod](nexus-publication-knowledge.md#register-a-published-mod)
to create its file and gallery bindings.

The scaffold does not create `BUILD.md`, `game-build.json`, provenance
files, build scripts, an Unreal project, or a generic backlog. Add each only
when the chosen implementation needs it. Keep durable local constraints in
architecture, following the [mod document roles](repository-documentation-rule.md);
`game-build.json` belongs to a game-bound contract; source
provenance belongs with actual game-derived inputs. A large active
investigation may use an ignored backlog under the mod, following the
[research workflow](research-workflow-rule.md#working-backlogs-for-large-tasks).

## Advance the mod

Once the implementation needs an Unreal project, use the
[standard mod setup](unreal-project-rule.md#standard-mod-layout) for folders,
public operations and the boundary between shared mechanics and mod-owned code.
The skeleton command does not create that implementation. For an existing mod,
use the [unification procedure](unreal-project-rule.md#unifying-an-existing-mod)
instead of recreating its directory or copying another mod's scripts.

For Blueprint authoring, follow the shared
[BPT workflow](../tools/BlueprintText/docs/blueprint-workspace.md) after preparing the required
project dependencies. The setup rule owns project authority and the boundary
for focused source-update operations; the BPT guide owns export/edit/apply.

Add `BUILD.md` when supported authoring or build operations exist, and index
those entry points from `AGENTS.md`. Keep the architecture and README honest
about what exists. A planned skeleton
does not claim a working mod, a supported game Update, or a release. When a
public producer exists, follow the [release workflow](release-and-installation-rule.md):
build first, diagnose only an actual failure, and seek a proportional game test
before claiming runtime behavior. Commit a skeleton or later research checkpoint
only after the user explicitly authorizes that concrete commit and its recorded
facts and status are accurate and useful; never commit an active backlog or raw
game-derived output.
