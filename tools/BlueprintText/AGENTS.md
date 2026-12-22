# BlueprintText index

Choose the guide for the current task. BPT edits supported Blueprint and DataAsset state in
a maintained Unreal project; packaging and gameplay acceptance belong to its
consumer.

- [Workspace workflow](docs/blueprint-workspace.md): export, edit, apply, preview,
  recover conflicts and accept native assets; JSON stays temporary.
- [Graph design: prototypes and finalization](../../docs/blueprint-graph-design-rule.md#optimize-when-finalizing):
  defer prototype cleanup, perform the finalization pass, and choose readable
  operations and boundaries.
- [Format reference](docs/blueprint-text.md): supported state, exact fields and
  lower-level interfaces when a source or tool contract needs clarification.
- [Source reading](docs/blueprint-text.md#read-graphs-without-unreal): inspect a
  graph compactly or reveal selected node, pin and declaration details.
- [Missing translations in assets or widgets](../voyage_tools/docs/localization.md#check-the-gathered-text):
  trace dynamic labels when the build reports full translation coverage.
- [Localize](../voyage_tools/docs/localization.md#localize-for-blueprint-calls):
  prepare a per-mod library for translated Blueprint text without a content plugin.
- Preview [one graph](docs/blueprint-text.md#view-one-graph),
  [a HUD widget](docs/blueprint-text.md#hud-widget-preview) or
  [a set of assets](docs/blueprint-text.md#browse-a-set-of-blueprints).
  For Git comparisons use [native asset review](docs/blueprint-workspace.md#compare-native-asset-revisions).
- [Create reflected calls](docs/blueprint-workspace.md#create-reflected-native-call-nodes)
  or [collapse an operation](docs/blueprint-workspace.md#extract-an-operation-into-a-collapsed-graph).
- [Project model preview](docs/blueprint-workspace.md#preview-a-project-model):
  view saved Static Meshes and rigid Actor Blueprint assemblies interactively.
- [DataAsset editing](docs/blueprint-workspace.md#edit-an-existing-dataasset):
  inspect and edit persistent properties on the asset and its owned objects.
- [Member-use search](docs/blueprint-text.md#find-member-uses): locate callers,
  callbacks or variable uses across an explicitly selected set of sources.
- [INI library](Library/IniFileParser/AGENTS.md): select a flat or sectioned
  parser for a consumer's settings.
- [Function libraries](docs/blueprint-text.md#blueprint-function-libraries): share
  stateless pure operations through a supported Blueprint Function Library.
- [Maintenance](docs/blueprint-text-maintenance.md): choose implementation owners
  and validation checks for a shared BPT change or a failed operation; consult
  the list of reviewed alternatives before evaluating a replacement.
- [Specialist decisions](../../docs/blueprint-text-maintenance-rule.md): review
  proposed shared contracts, unresolved limitations and alternative solutions.
