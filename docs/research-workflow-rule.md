# Research workflow

Research should explain the producer, consumer, owner, lifecycle, identity,
and data contract behind game behavior. A patch that happens to work is not by
itself a complete explanation. This document covers research decisions and
evidence; generated output follows the shared
[artifact lifecycle](artifact-lifecycle-rule.md), and tool commands live in the
[tool index](../tools/AGENTS.md).

After context compaction, recover from repository state rather than relying on
chat history. For a large active investigation, first read the backlog's
restart, current-state, and next-action sections. Use targeted searches and
bounded ranges of architecture or pitfall evidence; read a complete large
backlog only when those pointers are insufficient.

## Start with the question and its owner

1. State the behavior or contract that is unknown and identify the owning mod,
   tool, or repository area. Read its current rules and relevant architecture or
   research notes. Use shared patterns and [research pitfalls](research-pitfalls-knowledge.md)
   only where they address that question; do not read every large document by
   default.
2. Decide which evidence is game-build-specific. For saved game-derived inputs,
   compare their provenance with the installed Steam build ID. A producer that
   checks the build and re-extracts affected stock inputs during its run covers
   this step. General engine behavior instead follows its engine,
   serialization, and structural evidence.
3. When reflection data is needed, use the reviewed mapping selected by
   `python -B -m tools.mappings --resolve`. For an unmatched new
   Steam build or a demonstrated defect in the current entry, follow the
   [game-derived data rules](game-derived-data-rule.md) and the
   [offline mapping guide](../tools/mappings/docs/mappings.md).
4. Before an experiment, state the hypothesis, the one contract or variable to
   change, the distinguishable outcomes, and the decision supported by each
   outcome. If observation can answer the question, an in-game experiment is
   unnecessary.

Keep mod-specific evidence with the owning mod; preserve open hypotheses only
when needed in its ignored backlog. The
[documentation rule](repository-documentation-rule.md) prohibits committing
unverified claims without an explicit user request for those claims. Promote a
conclusion to shared `docs/` only when another mod can reasonably use it;
describe the reusable contract without turning one mod's trial history into a
general rule. Game-derived source inputs retained in Git follow the provenance
requirements in [the game-derived data rules](game-derived-data-rule.md).

## Working backlogs for large tasks

Until the requested end state works and all required acceptance checks pass,
record implementation mistakes, findings, decisions, and open checks in the
local ignored backlog. Do not edit durable documentation to describe a proposed
or partially working result, even as an uncommitted draft. A successful subtest
is evidence for the backlog, not completion of the task. Routine implementation
issues should be resolved by the agent; consult the user on process decisions,
scope, ownership, and acceptance criteria when those remain unresolved.

On completion, use the backlog to formulate the final durable documentation.
Document the resulting verified contracts, not the investigation chronology.
An explicit user request to establish a general process rule may be handled
immediately; it does not authorize premature documentation of the implementation.
The initial [new-mod skeleton](new-mod-rule.md#create-the-minimal-directory)
may state the goal and unknown implementation status before research is complete;
it does not establish a design or game contract.

Work history is overhead. Use a backlog only for a large investigation or a
prolonged fix that needs continuity across compaction or work sessions. Keep it
local, with the owning mod or tool; repository-wide work may keep its note in
the relevant repository area. Keep it outside `Tmp/` so routine cleanup cannot
remove it, and ignore it in Git. Never commit the backlog or turn it into
repository documentation, including JSON metadata or a narrative of completed checks.

Keep a short restart section with the current checkpoint, established evidence,
pending gates, next action, and links to the owning sources. Include an open
hypothesis only when it affects the next decision or is needed to resume work;
do not log every suspicion or observation.
Update it as the investigation changes; keep raw logs and full readbacks in
their appropriate ignored storage instead of copying them into the backlog.
Research commits must explain their own evidence and validation boundary
without relying on this uncommitted note.

When the work ends, retain only verified contracts that change a future decision,
in their owning documentation or tool. Rewrite them as current constraints;
do not copy the investigation or duplicate its manifests and evidence. Delete
the backlog rather than archiving its chronology in the repository.

## Native behavior in asset mods

For The Last Caretaker, design gameplay changes through assets, including
Blueprints. Treat the game's native implementation as read-only. When using
native findings to propose a change, identify the asset the mod controls and
how it affects the behavior. For example, the game may read a serialized
default, use a widget instance override, or invoke a Blueprint event.
If no such path is known, say which link is missing.

A direct call from a mod Blueprint to a native game function requires a
reflected function in the shipping game. A native call site or an editor
declaration alone cannot provide one. Check the registered owner, signature
and flags, and identify the live receiver for an instance method. A private
reflected function without `BlueprintCallable` can still be a candidate
through an editor declaration. Verify the cooked call in game before relying
on it. Follow internal helpers only as far as needed to explain the behavior
or assess an asset change.

## Choose the next investigation step

Choose the smallest observation or experiment that can distinguish the live
hypotheses. Start with the relevant public tool from the
[tool index](../tools/AGENTS.md), using the narrowest query and its compact
result. For the structure of one known Blueprint, a focused summary usually
suffices. For one known package, prefer narrow extraction to a broad scan.

When the question concerns stock behavior across assets, functions or
instances, [choose an AssetNav query](../tools/asset_nav/AGENTS.md)
before expanding to full exports or a wide scan. Revisit that choice when
you move from locating a symbol to explaining a result, checking side
effects or choosing a callback. Check the relevant owner and source
expression before relying on a static match. An empty Blueprint search
leaves native behavior open. If the catalog cannot answer, continue with
[focused inspection](../tools/voyage_tools/docs/asset-inspection.md) and relevant code.

For saved world state, use the [Voyage save CLI](../tools/saves/docs/voyage-save.md) as
a black box. Start with a filtered search if the persistent ID is unknown.
For before/after checks, follow that ID across slots from the same world history.
Report record presence and replacement links separately from any inferred cause
of disappearance. Use the documented JSON before considering raw GVAS or
parser internals. Follow the [public tool rules](game-derived-data-rule.md)
when the interface cannot answer the question.

Before asking the user to launch or test the game, weigh the information gained
against the time needed to start, observe, and close it. State what each
observable result would change about the next decision. Keep a known-good
baseline for a risky test and change one architectural variable at a time.
If the agent will start or close the game, follow the
[game process permission rule](game-experiment-rule.md#experiment-and-validation-workflow).
After one or two results that do not distinguish the hypotheses, return to
research or improve the observation instead of requesting another similar
gameplay test.

A controlled crash or visibly wrong result can be a useful discriminator when
the game process is disposable and a recoverable baseline exists. Keep its
observation and recovery boundary explicit.

Before a visibly heavy investigation, such as broad extraction, full indexing,
long decompilation, or wide binary scanning, explain its expected cost and
offer a lighter discriminating step if one exists. Escalate only when the
narrower step cannot answer the question or has already failed to do so.

## Record results and make research checkpoints

When moving from an experiment to an accepted Blueprint implementation, follow
the [graph prototype and finalization rules](blueprint-graph-design-rule.md#optimize-when-finalizing);
a research checkpoint alone does not trigger the optimization pass.

- Match every conclusion to its evidence and exact applicability. Keep per-run
  evidence in local output; preserve only the decision-relevant contract in
  documentation. Structural inspection, build, cook, and clean load are not
  proof of gameplay behavior; a compatibility claim needs the corresponding
  real-game test.
- Put stable mod-specific findings in its architecture or research notes and
  reusable cross-mod findings in shared documentation. Record an
  implementation constraint in [research pitfalls](research-pitfalls-knowledge.md)
  when it can prevent repeated mistakes, without recounting the failed attempts.
  One-off logs and measurements do not belong in committed guidance.
- Research may use intermediate checkpoint commits that are not intended to
  remain as permanent history. A later authorized operation may revert them or
  combine them into a durable result. Before each checkpoint, show the user its
  concrete scope, evidence, missing gates, and intended temporary or durable
  role, and obtain explicit commit authorization. Permission for one checkpoint
  does not authorize another or its later revert, squash, merge, amendment, or
  replacement.
- A checkpoint may record a useful intermediate fact or a reusable method whose
  claimed capability has been validated at the applicable level. It does not
  turn lower-level evidence into accepted gameplay behavior. Keep mod
  implementation, configuration, and producer changes uncommitted while their
  intended runtime behavior awaits a real-game test, unless the user explicitly
  authorizes that exact unvalidated checkpoint. Keep proposed current-state
  contracts in the ignored backlog until the required acceptance gates pass.
  A successful build, structural comparison, installation, clean load, or
  other lower gate authorizes the next test, not a commit. State every
  checkpoint's evidence and validation boundary and do not present it as a
  finished mod or release.
- Do not create commits merely to preserve observations. After explicit
  authorization, commit eligible source,
  methods, and documentation through the repository Git workflow; generated
  output follows the [artifact lifecycle](artifact-lifecycle-rule.md).
