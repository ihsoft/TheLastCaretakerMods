# Release and installation workflow

This policy applies to every mod in `mods/`, including mods still in research.
The mod's root `version.txt` records the latest locally finalized numbered
release. Use a non-negative decimal integer. `0` means the first numbered
release is still ahead, even if the mod already has an unnumbered Nexus file.
Display positive numbers as `V<N>`. Ordinary builds, installs and game tests
leave the release number alone.

Building or installing a candidate for development, debugging or a game test
does not prepare a release. Keep `version.txt` unchanged and record the net
player-visible changes in `## Next`. A request to finish and commit an
implementation also leaves the release number and numbered changelog sections
alone unless the user separately requests release preparation. The producer
may name several such ZIPs `<Mod>-V<N>.zip` using the same prospective number;
their distinct `Tmp/<Mod>/build-<identity>/` paths and original manifests
identify them. Do not advance the release counter to distinguish test builds.

## Finalize a release locally

Prepare the complete local handoff when the user requests a release or its
local preparation. A request for a build, test candidate, installation or
implementation finalization does not imply this step. Once release preparation
is requested, package validation is sufficient; a gameplay test or publication
is not required unless separately requested.

1. Select the next release number after `version.txt` (V1 for the first
   numbered release). Reuse the selected ZIP and its original manifest if
   available. Otherwise build and validate the candidate through the mod's
   public workflow.
2. Set `version.txt` to the selected number and finalize the player-facing
   [changelog](#changelog) for that exact ZIP. For a mod with a Nexus page,
   check its [local page files](nexus-publication-knowledge.md#mod-owned-page-files)
   against the release, including the manual install paths and dependencies.
3. Use the [shared installer](../tools/voyage_tools/docs/release-installation.md#release-installation)
   to create `artifacts/installations/<Mod>-V<N>/` with the ZIP and its original
   manifest. Give the user the retained ZIP path and leave the release changes
   uncommitted for review. Local retention can run independently of installing
   files in the game.

If retention fails, resolve the failure or report the incomplete handoff.
Retry with the same selected number. A Git commit requires a separate explicit
request under the [commit rule](repository-hygiene-rule.md).

## Publish a prepared release

Publish only when the user separately requests publication. Use the retained
ZIP, release number and numbered changelog section. Check any existing
downloads and resolve conflicting file identities before upload.

- For a first listing, follow [manual page preparation](nexus-publication-knowledge.md#manual-page-preparation).
  Once the release is public, [register it locally](nexus-publication-knowledge.md#register-a-published-mod)
  and verify the result with `status`. An existing public release without
  `Nexus/publication.toml` can go straight to registration.
- For a registered mod, follow the [Nexus release workflow](nexus-publication-knowledge.md#publish-a-retained-release).
  Review the page text diff in `plan`. Merge any unexpected remote edits
  locally and repeat the comparison before publishing.

A public listing for the exact file and version, or the user's explicit
confirmation that he published that file, establishes publication. The local
number, archive directory and installer output establish only local state.

Keep the active game Updates in [targets.toml](../tools/nexus/targets.toml)
under `supported_updates`, with the primary Update first. Update this list
when the main or beta channel changes. Keep `files` in each mod's
`Nexus/publication.toml` at its last published state until that mod is
published again.

Default to the mod's sole existing branch if still supported. With multiple
branches, ask which to update unless the user already specified the target.
Pass an explicit `--update` for a new branch. After verifying the release,
record its file ID and retain the mod's other supported branches. If the
user switched to only one Update, keep only that branch for this mod.
Removing a local binding does not archive a file on Nexus.
Reject inactive targets. Never infer compatibility from the ZIP or release number.

A new release for one Update
does not automatically replace a downloadable file for another still-supported
Update. Decide whether to add a parallel file or replace an existing file
before preparing the Nexus upload. Use the
[Update/version mapping](game-update-versions-knowledge.md) for player-facing
compatibility; keep Steam build IDs in technical build evidence and mapping
provenance.
Enter the target integer as the Nexus file version, without a `.0` suffix.

## Archive identity

Name the ZIP `<Mod>-V<N>.zip` using the mod directory name and prospective or
selected target number. Distinguish temporary runs by their directories under
`Tmp/<Mod>/` and their original manifests. Preserve
the exact ZIP through local finalization and publication. Resolve any attempt
to associate a different ZIP with the same release number explicitly.
Do not rename or rebuild an already retained historical package merely to make
its old name conform; the canonical rule applies when creating new candidates.
If the user explicitly changes the target release number after a game test,
keep the tested ZIP bytes and original build manifest. Rename the ZIP file to
the canonical name for the actual target without recompressing it. Name the
retained release directory for that target
and check whether any version-bearing content inside the ZIP makes the change
unsafe. Do not leave a local selection under the old release number or rebuild
solely to change a filename.

## Release archive

Each candidate ZIP intended for Vortex must deliver every game-consumed payload
file to the mod's required destination.
Do not wrap the payload in a release/version folder. Use the shared archive
producer for a standard IoStore triplet, including INI, content-plugin, and
LogicMods cases. It selects the standard layout and verifies the entry list,
payload readback, and any required override JSON. Its successful result
satisfies the structural ZIP check on the normal path. Consult
[Vortex layouts](vortex-release-archive-knowledge.md) when defining a
nonstandard destination or investigating an unexpected result; do not unpack
a successful routine archive merely to repeat the producer's checks.
Archive validation is structural. Claim Vortex
compatibility only after installing, enabling, and deploying that exact ZIP
in Vortex, then checking both required destinations and the absence of
unexpected deployed files; claim gameplay compatibility only after the
real-game test. A published ZIP remains immutable; packaging changes reach
users through a new release.

## Changelog

Write `mods/<Mod>/CHANGELOG.md` for players deciding what an update gives them.
Keep each entry short and focused on one feature or fix. Include a detail
when players need it to use the feature or understand the changed behavior.
Leave implementation details out. If the only changes since the last release
are internal, one short maintenance entry may explain why the binaries changed
without claiming a player-visible benefit. Do not claim better performance or
stability without evidence. Remove that entry if the section gains a
player-visible change. Keep the changelog outside the release ZIP.

`## Next` describes the player-visible difference if the current mod were
released today, or the sole maintenance entry allowed above. During ordinary
development, read the baseline release number
with `git show HEAD:mods/<Mod>/version.txt`. A local edit to the number alone
does not change that baseline. For a first release, describe what players get.

During development, edit only `## Next`. Existing numbered sections are
historical records. If a feature present in V7 is removed while developing
V8, add a removal entry to `Next`; the V7 entry records what shipped then.
If the feature was both introduced and removed since V7, delete its entry
from `Next`. If it changed several times, describe only the net change there.

When preparing a release, update `version.txt` and move the changes included
in the selected ZIP from `## Next` into the new `## V<N>` section together.
From that point, even while the release is uncommitted, `Next` describes only
changes in the working tree beyond that ZIP under the same entry criteria. If
none remain, keep the `## Next` heading empty.

## Game update and candidate builds

For a new final candidate that completes Blueprint graph changes, follow the
[graph finalization pass](blueprint-graph-design-rule.md#optimize-when-finalizing)
before building and validating that candidate.

From the repository root, run the command in `mods/<Mod>/AGENTS.md`.
Start Unreal producers outside the restricted sandbox. Use the returned
ZIP and release manifest. The producer and installer handle preconditions
and structural checks. Skip manual preflights and repeated checks. If a
running game blocks the operation, follow the [game session rule](game-experiment-rule.md).

Consult the [build guide](../tools/voyage_tools/docs/release-build.md#release-producers)
for environment setup, diagnostics or work that depends on the pipeline.
Inspect implementation only when the change or a reported problem requires it.
On a Steam build mismatch the producer warns and continues. For missing
mappings or a failed refresh, follow the [game update workflow](game-derived-data-rule.md).

Pass the chosen manifest to the [installer](../tools/voyage_tools/docs/release-installation.md#python-candidates)
to deploy a candidate. Complete the [local handoff](#finalize-a-release-locally)
only when the user asks to prepare a release.

Keep any gameplay observations separate from build provenance. The original
manifest preserves the game build ID and final ZIP digest under the shared
[hash rule](hash-usage-rule.md). Follow the [game-derived data rule](game-derived-data-rule.md)
for compatibility claims and pin changes. Never rebuild the package or
regenerate its manifest solely to change compatibility metadata.

## Output lifetime

Builds and installations used for experiments, feature development or game
tests belong under ignored `Tmp/<Mod>/`, with names such as `build-<identity>` or
`research-<subject>`. Keep the location of the next usable build in the active
task context or a large task's ignored backlog. A sequence of temporary
installations does not need a durable record of each replaced build, its hashes,
or its version. The installer may use hashes and backups while an installation
is in progress to detect a bad copy and recover a partial mutation. Once that
operation and any coupled settings edit have succeeded, those records are
disposable. Temporary outputs do not become release artifacts merely because
they were installed or tested in game.

Retain finalized releases in `artifacts/installations/<Mod>-V<N>/`. Each
directory holds the exact ZIP and its original manifest for upload and rollback.
Loose build intermediates stay in `Tmp/`. The installer checks the manifest
against the archive and can reinstall from the retained pair. On a repeated
handoff, reuse an existing pair after confirming its identity. A different
package under the same number requires explicit resolution. Historical
timestamped directories may still support restoration; establish their owner
and recovery value before moving or removing them.

`Voyage/Content/Paks` and `LogicMods` contain only files consumed by the game.
Never copy a ZIP into either directory, including for a temporary build. A
release archive is validated as an input and retained in repository artifacts;
its presence in the game directory provides no runtime value.

## Installation and rollback

Distribute settings INI files as complete files in the release ZIP. First
installation and updates use those exact files; do not add automatic INI merge,
key migration or user-value preservation. A local candidate installer must use
the selected archive's INI and include its replacement in the recoverable
installation operation. Recovery backups restore failed writes, not values
from a previous version after successful installation.

The operator keeps track of two ready packages: **current** and **previous**.
If the current package fails a game test, reinstall the previous package as it
is. The path to each working package can stay in the active task context or an
ignored backlog when the task is large. There is no release history of
`replaces` relationships, installed predecessor hashes, or backup chains.

An installer may create a transaction record and copy existing files under
`Tmp/<Mod>/installations/` while an installation or coupled settings edit is in
progress. These are short-lived recovery data for an interrupted operation, not a package to
choose for rollback after testing. Never put them in the versioned release
directory. A settings backup has the same limited purpose: retain the prior
INI bytes for recovery from a failed replacement, then discard the operation
record once it has completed. Keep failure evidence in `Tmp/` only while it is
needed to resolve that failure.

Check that the game is closed immediately before changing installed files,
backup existing targets, install from a validated manifest, read back every
installed file, and restore or stop with explicit recovery evidence on failure.
Follow the [shared installer contract](../tools/voyage_tools/docs/release-installation.md#release-installation)
and any owning mod's additional layout or settings contract.
Do not silently change loader configuration. Report the installed package,
physical destination, installation manifest and any unresolved recovery state.
