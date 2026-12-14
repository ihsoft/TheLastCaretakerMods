# Tool index

Choose the current task, then read only the linked guide. The
[tool catalog](tool-catalog.md) lists commands by intent. Shared repository
rules remain in the [repository index](../AGENTS.md).

For Windows PowerShell commands, use the [shared script launcher](powershell-execution.md),
including when a guide shows an older direct `.ps1` invocation.

| Task | Guide |
| --- | --- |
| Explore relationships across shared tool source files | [Graphify for shared tools](graphify.md) |
| Queue shared Unreal builds, commandlets or editor sessions | [Unreal coordination](unreal-coordination.md) |
| Build or attach ready native support to an Unreal project | [Unreal editor support](unreal-editor-support.md) |
| Inspect/export project images or audio, or explicitly import their replacements | [Project resources](unreal-resources.md) |
| Import a complete rigid GLB model with hierarchy and movable parts into a project | [GLB model import](unreal-glb-import.md) |
| Select a part of an external mesh by a local plane before import | [GLB selection](glb-tools.md#select-whole-triangles) |
| Refresh or validate a supported VoyageItem DataAsset from a patch recipe | [VoyageItem project updates](voyage-item-patch.md) |
| Read native project DataAssets for conversion or convert their fresh cooked serialization | [DataAsset conversion](data-asset-conversion.md) |
| Pack a plugin registry or other explicitly mapped extra files into a PAK | [Additional-file PAK](pak-files.md) |
| Create a mod skeleton, unify its execution scripts or prepare its INI | [Mod setup](mod-setup.md) |
| Find, summarize, or extract a game asset | [Asset inspection](asset-inspection.md) |
| Identify what owns a stock behavior or choose the next query after a partial match | [AssetNav query guide](asset-nav.md#choose-a-query) |
| Find stock asset dependencies, consumers, paths and exact reference fields | [AssetNav graph](asset-nav.md#stock-asset-graph) |
| Find serialized properties, inherited values and instance overrides | [AssetNav properties](asset-nav.md#stock-asset-properties) |
| Trace possible access to a widget instance | [AssetNav instance access](asset-nav.md#instance-access-paths) |
| Trace Blueprint callers, property access and event handlers | [AssetNav logic](asset-nav.md#blueprint-logic) |
| Trace handlers supplied to Blueprint subscription helpers | [AssetNav delegate arguments](asset-nav.md#blueprint-delegate-arguments) |
| Follow a Blueprint event across functions and parent classes | [AssetNav call paths](asset-nav.md#blueprint-call-paths) |
| Find what a Blueprint caller passes or where an output comes from | [AssetNav arguments and local values](asset-nav.md#blueprint-arguments-and-local-values) |
| Check conditions and possible assignments before a Blueprint statement | [AssetNav control flow](asset-nav.md#blueprint-control-flow) |
| Trace a result or possible changes across Blueprint calls | [AssetNav values and effects](asset-nav.md#blueprint-values-and-effects-across-calls) |
| Find base classes, USMAP fields and reflected callback signatures | [AssetNav reflection](asset-nav.md#reflected-classes-and-functions) |
| Trace native callbacks, direct calls and delegate sites | [AssetNav native evidence](asset-nav.md#native-calls-and-subscriptions) |
| Compare Steam builds and identify mods to check after an update | [AssetNav comparisons](asset-nav.md#compare-steam-builds) |
| Build the stock graph or measure export coverage | [AssetNav catalog](asset-nav.md#stock-package-catalog) |
| Find actor IDs by item, class or cell in a Voyage world save (`.sav`), compare actors or unpack GVAS | [Save inspection](voyage-save.md) |
| Export, cook, or inspect a model or material | [Model and material tools](model-and-material-tools.md) |
| Give a project DataAsset a Voyage primary ID during cook | [Voyage primary assets](release-build.md#voyage-primary-assets) |
| Generate a standalone asset registry from cooked asset JSON | [Asset registry](asset-registry.md) |
| Supply missing primary asset defaults for a reviewed game build | [Primary asset profile](mappings.md#primary-asset-profile) |
| Resolve, generate or register game mappings | [Mappings](mappings.md) |
| Build a mod candidate or verify its container | [Release build](release-build.md) |
| Package, inspect, install, retain, or restore a release | [Release installation](release-installation.md) |
| Inspect the shipping executable | [Executable inspection](executable-inspection.md) |
| Repair a missing or invalid published binary, or change a toolchain | [Toolchain maintenance](toolchain-maintenance.md) |
| Diagnose an unexpected native tool result or test a toolchain change | [Toolchain validation](toolchain-validation.md) |
| Report game-asset and release tool use | [Tool use and reporting](tool-use-and-reporting.md) |
| Measure explicitly requested agent work | [Agent work measurement](agent-work-measurement.md) |
| Create or edit Blueprints for new and existing mods (requires a prepared Unreal project with the needed dependencies) | [Blueprint workspace](blueprint-workspace.md) |
| Review Blueprint or DataAsset changes between Git asset revisions | [Native asset revision review](blueprint-workspace.md#compare-native-asset-revisions) |
| Look up BlueprintText formats, schemas and lower-level interfaces | [BlueprintText reference](blueprint-text.md) |
| Inspect and edit properties of an existing project DataAsset and its owned objects | [DataAsset workflow](blueprint-workspace.md#edit-an-existing-dataasset) |
| Evaluate or maintain shared BPT tools and guidance | [BPT maintenance](blueprint-text-maintenance.md) |
| Extract selected BPT nodes into a named collapsed graph | [Workspace Collapse](blueprint-workspace.md#extract-an-operation-into-a-collapsed-graph) |
| Copy a native flat or sectioned UObject INI parser into a mod | [INI parser source library](BlueprintText/Library/IniFileParser/AGENTS.md) |
| View or render one exported Blueprint graph offline | [Graph preview](blueprint-text.md#view-one-graph) |
| Read a BPT graph compactly and reveal exact node/pin details | [Source reading](blueprint-text.md#read-graphs-without-unreal) |
| Find BPT callers, callbacks and variable accesses across selected sources | [Member-use search](blueprint-text.md#find-member-uses) |
| Create native or pure static Blueprint library calls from reflected pin definitions | [Call templates](blueprint-workspace.md#create-reflected-native-call-nodes) |
| Preview and annotate an exported HUD widget layout | [HUD preview](blueprint-text.md#hud-widget-preview) |
| Preview a saved project Static Mesh or rigid Actor Blueprint assembly | [Project model preview](blueprint-workspace.md#preview-a-project-model) |
| Browse exported Blueprints or review an explicitly marked set of changes | [Batch preview index](blueprint-text.md#browse-a-set-of-blueprints) |
