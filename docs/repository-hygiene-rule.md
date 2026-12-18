# Repository hygiene

## Chat scope

Each chat has its own task. Context from other chats can inform that task.
If a request falls outside it, ask whether the user meant to send it here
and wants to switch tasks in this chat. Wait for confirmation before
discussing solutions, investigating or running tools for the new topic,
even when another chat makes the request easy to understand.

## Script implementation

Write new repository and mod scripts in Python 3. Existing PowerShell entry
points keep their documented interfaces. When Python needs one of them, use
the [shared launcher](../tools/powershell-execution.md).

Keep argument handling in the CLI and put the operation in named functions.
Use classes where data and behavior belong together, and modules where logic
has a distinct responsibility or multiple callers. Reuse suitable libraries
and repository helpers. A small operation can stay in one file.

## Repository work

- `VoyageAutoLoader`, `PearFix`, and `LazarusReturn` are historical mods. They
  were maintained before game Update 6 and are unsupported from Update 6 onward.
  Exclude all three from future game updates, bulk migrations, rebuilds, and
  compatibility checks, including requests covering all mods. Work on one of
  them only when the user explicitly names it for that task.
- Create a commit only after the user explicitly authorizes that commit. A
  request to edit, research, build, validate, install, prepare a release, or
  continue work does not imply commit permission. Earlier permission applies
  only to the reviewed scope it covered and is not standing authorization for
  later commits. Prepare and validate the change first; if the user has not
  already requested its commit, present the concrete result and wait. This gate
  also applies to temporary research checkpoints. Any later revert, squash,
  merge, amend, or replacement of such a checkpoint requires its own explicit
  authorization when it creates or rewrites repository history.
- Serialize every Git-state mutation through the repository `git-transaction`
  semaphore documented in `tools/repository-git-coordination.md`. Normal scoped
  commits must use `tools/commit_repository_changes.py`, which owns exact-path
  staging, commit, and post-commit verification inside one lock. Do not run
  direct `git add`, `git commit`, or another index/HEAD/ref mutation, and never
  split staging and commit across lock acquisitions. Read-only Git commands and
  edits/builds on explicitly disjoint paths may remain concurrent. If the lock
  is busy, wait or report its recorded owner; never delete an active lock.
- Preserve unrelated worktree changes and stage only the exact files belonging
  to the validated change.
- For BPT-authored changes, commit accepted Unreal assets and maintained source
  inputs. Keep exported JSON and previews temporary under the
  [BPT source contract](../tools/blueprint-workspace.md#source-of-truth-and-git).
  Unapplied JSON is a proposal, not a completed project change.
- When a mod change alters the [player-facing release notes](release-and-installation-rule.md#changelog),
  update its `CHANGELOG.md` in the same proposed commit.
- For mods with [Nexus page files](nexus-publication-knowledge.md#mod-owned-page-files),
  check the local summary, description and dependencies when features, controls,
  settings, requirements, installation or removal change. Update affected
  files alongside the mod. This does not authorize a remote edit.
- When changing C++ editor tooling, follow the
  [shared helper conventions](../tools/toolchain-maintenance.md#shared-generator-helpers)
  for named constants and semantic reflected-pin roles.
- Keep toolchain-specific ignore rules in the owning mod. The repository root
  should contain only genuinely repository-wide ignore patterns.
- Temporary probe mods/containers are allowed while isolating risk, but remove
  them from user-facing mod folders and the installed game after the result is
  understood. Keep reusable standalone inspectors under `tools/`.
- A container whose purpose includes overriding an existing stock virtual
  package must use a basename ending in `_P`. Additive-only containers are not
  subject to a blanket rename. The suffix establishes Unreal patch-order
  intent; it is not runtime proof that a particular duplicate provider won.
