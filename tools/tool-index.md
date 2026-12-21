# Tool index

Choose the current task, then read only the linked guide. The
[tool catalog](tool-catalog.md) lists commands by intent. Shared repository
rules remain in the [repository index](../AGENTS.md).

| Task | Guide |
| --- | --- |
| Explore relationships across shared tool source files | [Graphify for shared tools](graphify.md) |
| Queue shared Unreal builds, commandlets or editor sessions | [Unreal coordination](unreal-coordination.md) |
| Build or attach ready native support to an Unreal project | [Unreal editor support](unreal-editor-support.md) |
| Generate or check local Voyage editor declarations and clean up unused stubs | [Editor declarations for Blueprint graphs](release-build.md#editor-declarations-for-blueprint-graphs) |
| Inspect/export project images or audio, or explicitly import their replacements | [Project resources](unreal-resources.md) |
| Import a complete rigid GLB model with hierarchy and movable parts into a project | [GLB model import](unreal-glb-import.md) |
| Select a part of an external mesh by a local plane before import | [GLB selection](glb-tools.md#select-whole-triangles) |
| Keep a cooked game Blueprint as a parent, preserve placed instances or generate editor declarations | [Cooked Blueprint inheritance](release-build.md#inheriting-a-cooked-game-blueprint) |
| Import a stock DataAsset, redirect a soft reference or an enum-keyed map entry, or refresh VoyageItem declarations | [DataAsset imports](release-build.md#importing-editable-stock-dataassets) |
| Read native project DataAssets and their owned objects through Unreal | [Native DataAsset readback](data-asset-readback.md) |
| Pack a plugin registry or other explicitly mapped extra files into a PAK | [Additional-file PAK](pak-files.md) |
| Find, read or extract an individual file from stock PAKs or one mod PAK | [PAK reader](asset-inspection.md#read-pak-files) |
| Create a mod skeleton, unify its execution scripts or prepare its INI | [Mod setup](mod-setup.md) |
| Find, summarize, or extract a game asset | [Asset inspection](asset-inspection.md) |
| Check a loose cooked package before packing | [Cooked package readback](asset-inspection.md#read-a-loose-cooked-package) |
| Identify who owns a stock behavior or choose a follow-up query | [AssetNav query index](asset_nav/AGENTS.md) |
| Explore saved Unreal projects before cooking, find source dependencies or compare shipped paths | [AssetNav saved projects](asset_nav/AGENTS.md#saved-projects) |
| Index cooked mods, find affected mods or check conflicting overrides | [AssetNav cooked mods](asset_nav/AGENTS.md#cooked-mods) |
| Locate mounted PAK files, identify providers or compare mod paths with stock | [AssetNav PAK files](asset_nav/examples/mods.md#pak-files) |
| Search packaged INI settings, JSON, plugin descriptors or translations | [AssetNav PAK content](asset_nav/examples/mods.md#search-pak-content) |
| Trace cooked primary IDs, registry entries and package providers | [AssetNav registry](asset_nav/examples/mods.md#asset-registrations) |
| Find dependencies, consumers, stored values, overrides and widget instances | [AssetNav assets and instances](asset_nav/AGENTS.md#assets-and-instances) |
| Trace Blueprint calls, delegates, arguments, branches, results and indirect writes | [AssetNav Blueprint behavior](asset_nav/AGENTS.md#blueprint-behavior) |
| Find reflected signatures, native calls and subscription sites | [AssetNav reflection and native code](asset_nav/AGENTS.md#reflection-and-native-code) |
| Compare Steam builds, build the stock graph or check coverage | [AssetNav updates and maintenance](asset_nav/AGENTS.md#updates-and-maintenance) |
| Find actor IDs by item, class or cell in a Voyage world save (`.sav`), compare actors or unpack GVAS | [Save inspection](voyage-save.md) |
| Export, cook, or inspect a model or material | [Model and material tools](model-and-material-tools.md) |
| Regenerate a project mesh on game updates or validate a packed Nanite mesh | [StaticMeshes in Python builds](release-build.md#derived-staticmeshes) |
| Give a project DataAsset a Voyage primary ID during cook | [Voyage primary assets](release-build.md#voyage-primary-assets) |
| Refresh class defaults for a reviewed game build | [Native constructor defaults](mappings.md#native-constructor-defaults) or [primary asset profile](mappings.md#primary-asset-profile) |
| Resolve, generate or register game mappings | [Mappings](mappings.md) |
| Diagnose a native tool under time and memory limits | [Native diagnostics](toolchain-validation.md#bounded-native-diagnostic) |
| Build a mod candidate or verify its container | [Release build](release-build.md) |
| Fix incomplete translations or add a language to a mod | [Translation errors](localization.md#fix-translations) or [target setup](localization.md#set-up-a-target) |
| Package, inspect, install, retain, or restore a release | [Release installation](release-installation.md) |
| Register a manually published mod, publish or verify a release, check a gallery, plan a branch change or edit page text | [Nexus CLI](../docs/nexus-publication-knowledge.md) |
| Inspect the shipping executable | [Executable inspection](executable-inspection.md) |
| Repair a missing or invalid published binary, or change a toolchain | [Toolchain maintenance](toolchain-maintenance.md) |
| Maintain UAssetAPI or UAssetGUI, or investigate a gap in Voyage Tools | [Optional fork maintenance](uasset.md) |
| Maintain the jmap fork | [Build jmap with Cargo](toolchain-maintenance.md#jmap-fork) |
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
