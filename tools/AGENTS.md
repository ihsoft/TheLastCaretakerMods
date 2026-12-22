# Restricted Paths
- Never read, list, or search inside `tools/keys/`. Let build/runtime tools access those files directly.

# Tools by task

Choose a row below, then use the focused guide and local help. The
[operation catalog](docs/tool-catalog.md) lists exact commands for less common tasks.
For supported use, stay on the documented interface. Open implementation or
tests only for tool maintenance, missing behavior, failures or discrepancies.
Follow stricter package guidance such as the [AssetNav index](asset_nav/AGENTS.md).

Python scripts import operations and pass values directly. Reserve command
lines for interactive use and external processes such as Unreal, a service
or an isolated worker. Keep argument parsing and console output in the CLI.

| Task | Guide |
| --- | --- |
| Build, inspect, install or troubleshoot a mod | [Voyage Tools](voyage_tools/AGENTS.md) |
| Work on Blueprints, UI, properties, diffs or previews | [BlueprintText](BlueprintText/AGENTS.md) |
| Research stock game, projects, conflicting mods and updates | [AssetNav](asset_nav/AGENTS.md) |
| Explore relationships across shared tool source files | [Graphify for shared tools](graph/docs/graphify.md) |
| Launch Unreal, run editor Python, build or pack | [Unreal launch API](UnrealEditorSupport/docs/unreal-editor-support.md#launch-unreal-from-python) |
| Run an external program from a Python tool | [External programs](docs/maintenance.md#external-programs) |
| Reserve the queue across steps or open an interactive editor | [Unreal coordination](coordination/docs/unreal-coordination.md) |
| Build or attach ready native support to an Unreal project | [Unreal editor support](UnrealEditorSupport/docs/unreal-editor-support.md) |
| Inspect/export project images or audio, or explicitly import their replacements | [Project resources](project_assets/docs/unreal-resources.md) |
| Import a complete rigid GLB model with hierarchy and movable parts into a project | [GLB model import](project_assets/docs/unreal-glb-import.md) |
| Select a part of an external mesh by a local plane before import | [GLB selection](glb/docs/glb-tools.md#select-whole-triangles) |
| Read native project DataAssets and their owned objects through Unreal | [Native DataAsset readback](project_assets/docs/data-asset-readback.md) |
| Create a mod skeleton, unify its execution scripts or prepare its INI | [Mod setup](docs/mod-setup.md) |
| Trace cooked primary IDs, registry entries and package providers | [AssetNav registry](asset_nav/examples/mods.md#asset-registrations) |
| Find actor IDs by item, class or cell in a Voyage world save (`.sav`), compare actors or unpack GVAS | [Save inspection](saves/docs/voyage-save.md) |
| Export, cook, or inspect a model or material | [Model and material tools](docs/model-and-material-tools.md) |
| Refresh class defaults for a reviewed game build | [Native constructor defaults](mappings/docs/mappings.md#native-constructor-defaults) or [primary asset profile](mappings/docs/mappings.md#primary-asset-profile) |
| Resolve, generate or register game mappings | [Mappings](mappings/docs/mappings.md) |
| Prepare a Nexus draft, register a published mod, publish or verify a release, check a gallery, plan a branch change or edit page text | [Nexus CLI](../docs/nexus-publication-knowledge.md) |
| Inspect the shipping executable | [Executable inspection](native_access/docs/executable-inspection.md) |
| Maintain UAssetAPI or UAssetGUI, or investigate a gap in Voyage Tools | [Optional fork maintenance](uasset/docs/uasset.md) |
| Report game-asset and release tool use | [Tool use and reporting](docs/tool-use-and-reporting.md) |
| Measure explicitly requested agent work | [Agent work measurement](repository/docs/agent-work-measurement.md) |
| Check Git inputs, export a revision or prepare a dependency checkout | [Git API](repository/docs/repository-git-coordination.md#python-git-api) |
| Commit exact paths or serialize another Git mutation | [Git coordination](repository/docs/repository-git-coordination.md) |
| Extend a tool, add a test or diagnose a missing operation | [Maintenance](docs/maintenance.md) |
