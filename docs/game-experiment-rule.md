# Experiment and validation workflow

For selecting retained automated tests and avoiding duplicate coverage, use
the [test scope rule](testing-rule.md). The scenarios below establish game
acceptance; they do not automatically become permanent regression suites.
The [release candidate handoff](release-and-installation-rule.md#finalize-a-release-locally)
is independent of experiments and requires no gameplay test.

- Before starting or closing the game, obtain the user's explicit permission
  for those actions in the specific check. The user may authorize both together.
  A request to test a mod in game, an isolated launch, or access to a save does
  not authorize starting or closing the process. Include any planned automatic
  restart in the agreement; otherwise stop and ask before another launch or
  closure. This also applies to an optional
  [live mapping comparison](game-derived-data-rule.md).
  Do not interrupt an existing game session without the user's permission.
- Install all new DML mods' container files together directly in
  `Voyage/Content/Paks/LogicMods` so DML can discover them. A virtual actor path
  or a previously registered mod working elsewhere is not proof of fresh
  discovery. See the [DML installation contract](../docs/voyage-cooked-asset-toolchain-knowledge.md#dml-actor-identity-and-physical-installation).
- Never replace installed mod or game files while the game is running. The
  user may play while repository-only work continues; do not interrupt or
  alter his current game session.
- Do not ask the user in advance whether the game is closed. Once installation
  is authorized and the candidate has passed its required review/validation,
  the installing agent checks the actual game process immediately before
  mutation. If absent, install without another user question. If running, leave
  installed files untouched, report the blocker and wait for the user; do not
  close the game to make installation possible. Unknown process state is not
  proof that it is closed.
  On resumption, check again. This rule does not grant installation authority
  to research-only work or waive the manifest, backup and readback gates.
- Before a risky test, preserve an exact known-good package, change one
  architectural variable, state the expected outcomes, and record the actual
  game result immediately. Published packages in `artifacts/installations/`
  already have known-good status under the
  [release workflow](release-and-installation-rule.md#output-lifetime);
  do not search for separate gameplay-validation evidence for them.
- A successful compile, cook, container verification, clean log, or load is
  not gameplay/UI validation. To claim an observed gameplay or UI result,
  test the relevant behavior in game. Save/load and removal compatibility
  are separate claims and require their own tests.
- During a gameplay experiment, keep implementation, configuration and build
  changes uncommitted until the test confirms the intended behavior. Keep proposed
  architecture, rules, knowledge, and other current-state documentation in an
  ignored owning backlog. After the game test passes, prepare the exact tested
  change and its durable conclusions for review without rebuilding the candidate merely
  to obtain a clean-source package. Commit them only after explicit user
  authorization. An explicit user request for an unvalidated checkpoint is the
  only exception and must preserve the missing validation boundary.
- If an experiment removes control, causes autonomous behavior, corrupts UI,
  or crashes, restore the previous known-good package through the
  [installation and rollback workflow](release-and-installation-rule.md#installation-and-rollback)
  instead of layering speculative fixes on the unknown installed state.
