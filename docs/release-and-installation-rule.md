# Release and installation workflow

This policy applies to every mod in `mods/`, including mods still in research.
The mod's root `version.txt` records the latest locally finalized numbered
release. Use a non-negative decimal integer. `0` means the first numbered
release is still ahead, even if the mod already has an unnumbered Nexus file.
Display positive numbers as `V<N>`. Ordinary builds, installs and game tests
leave the release number alone.

## Finalize a release locally

A request to prepare or make a release ends with a local handoff:

1. Select the next release number after `version.txt` (V1 for the first
   numbered release). Reuse the selected game-tested ZIP and its original
   manifest if available. Otherwise build and validate the candidate through
   the mod's public workflow and complete its game test.
2. Set `version.txt` to the selected number and finalize the player-facing
   [changelog](#changelog) for that exact ZIP.
3. Use the [shared installer](../tools/release-installation.md#release-installation)
   to create `artifacts/installations/<Mod>-V<N>/` with the ZIP and its original
   manifest. Give the user the retained ZIP path and leave the release changes
   uncommitted for review.

If retention fails, resolve the failure or report the incomplete handoff.
Retry with the same selected number. A Git commit requires a separate explicit
request under the [commit rule](repository-hygiene-rule.md).

## Publish a prepared release

Start the Nexus workflow only when the user separately requests publication.
Use the prepared release's retained ZIP, number and
numbered changelog section. Compare the target with the public files on the
mod's Nexus page and resolve any conflicting file identity before upload.
A public listing for the exact file and version, or the user's explicit
confirmation that he published that file, establishes publication. The local
number, archive directory and installer output establish only local state.

Before publication, identify the supported game Update and whether an older
Update remains in use on the main or beta channel. A new release for one Update
does not automatically replace a downloadable file for another still-supported
Update. Decide whether to add a parallel file or replace an existing file
before preparing the Nexus upload. Use the
[Update/version mapping](game-update-versions-knowledge.md) for player-facing
compatibility; keep Steam build IDs in technical build evidence and mapping
provenance.
Enter the target integer as the Nexus file version, without a `.0` suffix.

## Archive identity

Name the ZIP `<Mod>-V<N>.zip` using the mod directory name and target number.
Distinguish temporary runs by their directories under `Tmp/<Mod>/`. Preserve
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

Every selected release candidate has one ZIP intended for Vortex. Its entries
must deliver every game-consumed payload file to the mod's required destination.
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

Every mod owns `mods/<Mod>/CHANGELOG.md`. Its audience is players downloading
the release, not developers or agents maintaining the repository. It is source
for release notes, not payload: never put it inside the Vortex ZIP.
`## Next` describes the player-visible difference between the latest finalized
release and the version that would be published now. It is not a history of
commits, candidates, experiments, reversals, or implementation steps. Do not
use build logs, Git history, architecture documents, or a descriptive ZIP
filename as a substitute.

Before committing a change to a mod, determine whether the resulting mod changes
what a player receives or observes relative to the latest finalized release. If
it does, update `Next` in the same proposed commit. Keep its text aligned with
the current cumulative result: rewrite or remove an earlier entry when later
work changes, supersedes, or reverts that result. A reverted intermediate
change leaves no changelog entry. Experimental work that is not being accepted
into the mod does not enter the changelog. Internal refactors, build/test tools,
local candidate installation, validation and repository organization are not
player-facing changes. For example, changing how a development script copies
an INI does not change what players receive through the published archive.
If internal work also fixes a player-visible problem, describe that result,
not the implementation or production steps. A purely internal change needs no
changelog entry.

At local finalization, check that `Next` accurately describes the selected ZIP.
Resolve missing player-facing notes with the user. Rename the section to
`## V<N>` and create a fresh empty `## Next`. Use the numbered section for the
Nexus file changelog, even if development has since added new entries to
`Next`. Keep existing historical sections as recorded.

## Game update and candidate builds

The normal path is: run the public builder, install its candidate through the
owning documented entry point, test that exact ZIP in the game, keep that
selected candidate under `Tmp/<Mod>/` until local finalization. Use the
documented producer and installer commands; do not add
a separate game-version or installation-status preflight. The producer and
installer own their game identification and installed-file checks. A running
game is a reported blocker for a phase that needs it closed, not a reason to
inspect game contracts manually.

Run the mod's public builder before manually inspecting game contracts. If its
only blocker is the pinned Steam build ID in `game-build.json`, rerun with
`-IgnorePinnedGameVersion`. The flag never changes the actual build ID in the
candidate's evidence or waives fresh-input and package checks. Missing current
mappings are a separate prerequisite; resolve them and retry. Analyze the
specific failing contract only when these inexpensive paths fail.

Offer an in-game test for a successful candidate. A passing build alone does
not establish gameplay compatibility or authorize committing implementation
and current-state documentation that still await that test. Keep such changes
uncommitted and record proposed documentation in the ignored owning backlog.
After the game test passes, prepare the exact tested implementation and its
durable documentation for review; commit them only with explicit user
authorization. Update the pin for future default builds and record the exact
tested ZIP's existing `Tmp/` path in the active context or ignored backlog when
it is selected for release preparation. Prefer a meaningful
`release-candidate-V<N>` output name when the producer supports choosing it,
but do not move or rebuild an existing candidate merely to rename it. Changing
the pin is metadata work; it must not silently
replace the tested package. Record the game-test result separately from build
provenance: the candidate manifest must keep the game build ID and the one
allowed final-ZIP digest from the original build under the shared
[hash rule](hash-usage-rule.md). Do not rebuild or regenerate its manifest
merely to update a tested-game version or other post-test metadata. Selection
does not promote the candidate into `artifacts/`: keep the exact ZIP and its
original manifest in `Tmp/` until the release is explicitly finalized or the candidate is rejected.

## Output lifetime

Builds and installations used for experiments or feature development belong
under ignored `Tmp/<Mod>/`, with names such as `build-<identity>` or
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
Follow the [shared installer contract](../tools/release-installation.md#release-installation)
and any owning mod's additional layout or settings contract.
Do not silently change loader configuration. Report the installed package,
physical destination, installation manifest and any unresolved recovery state
before requesting its gameplay test.
