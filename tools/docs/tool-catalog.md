# Tool catalog

Find a public entry point by intent. Its guide has the arguments, results, and
failure handling. Script paths in this table are relative to the repository's
tools directory. Run commands from the repository root. In Python, import
the operation documented in its guide instead of starting another CLI.

| Intent | Public entry point | Guide |
| --- | --- | --- |
| Query shared tool dependencies with incremental refresh | `tools.graph.open_graph()`, `python -B -m tools.graph` | [Graphify](../graph/docs/graphify.md) |
| Wait for a shared Unreal execution slot and run a producer | `python -B -m tools.coordination.unreal` | [Unreal coordination](../coordination/docs/unreal-coordination.md) |
| Build or attach native editor support for content and C++ projects, or recover its installation | `UnrealEditorSupport/prepare.py` | [Unreal editor support](../UnrealEditorSupport/docs/unreal-editor-support.md) |
| Generate, check or prune local editor declarations | `python -m tools.voyage_tools declare`, `declare()` | [Editor declarations for Blueprint graphs](../voyage_tools/docs/release-build.md#editor-declarations-for-blueprint-graphs) |
| Inspect, export or explicitly import project Texture2D/SoundWave resources | `python -B -m tools.project_assets resources` | [Project resources](../project_assets/docs/unreal-resources.md) |
| Import a complete rigid GLB hierarchy as project resources and an Actor Blueprint | `python -B -m tools.project_assets import-glb` | [GLB model import](../project_assets/docs/unreal-glb-import.md) |
| Check GLB import request boundaries and coordinate conversion without Unreal | `python -B -m unittest tools.UnrealGlbImport.tests.test_import` | [Importer checks](../project_assets/docs/unreal-glb-import.md#tool-maintenance-checks) |
| Check resource request boundaries and optional editor import/export integration | `python -B -m tools.UnrealResources.tests.test_resources` | [Resource tool checks](../project_assets/docs/unreal-resources.md#tool-maintenance-checks) |
| Import/export Blueprint text or discover operations | `BlueprintText/blueprint_text.py` (schema 1), `BlueprintText/asset_text.py` (schema 2) | [BlueprintText](../BlueprintText/docs/blueprint-text.md) |
| Operate a Blueprint JSON workspace in an existing project | `BlueprintText/blueprint_workspace.py` | [Blueprint workspace](../BlueprintText/docs/blueprint-workspace.md) |
| Review two Git revisions of saved Blueprint/DataAsset assets | `BlueprintText/git_review.py` | [Git asset review](../BlueprintText/docs/blueprint-workspace.md#compare-native-asset-revisions) |
| Duplicate a native UObject or function-library asset into a mod | `BlueprintText/blueprint_workspace.py CopyAsset` | [Native library copy](../BlueprintText/docs/blueprint-workspace.md#copy-a-native-library-asset) |
| Inspect/edit a project DataAsset; review changes or full state against an exported baseline | `BlueprintText/blueprint_workspace.py ExportDataAsset`, then `Apply`/`Preview` (optional paired `--comparison-workspace`/`--comparison-label`) | [DataAsset workflow](../BlueprintText/docs/blueprint-workspace.md#edit-an-existing-dataasset) |
| Preview a saved project Static Mesh or rigid Actor Blueprint assembly interactively | `BlueprintText/blueprint_workspace.py ModelPreview` | [Project model preview](../BlueprintText/docs/blueprint-workspace.md#preview-a-project-model) |
| Generate native or pure static Blueprint library call templates for a workspace source | `BlueprintText/blueprint_workspace.py CallTemplates` | [Call templates](../BlueprintText/docs/blueprint-workspace.md#create-reflected-native-call-nodes) |
| Check native call templates through strict Apply and fresh-process inspection | `python -B -m tools.BlueprintText.tests.acceptance CallTemplates` | [Blueprint checks](../BlueprintText/docs/blueprint-text.md#checks) |
| Transition a literal call to optional arguments without changing its values | `BlueprintText/asset_text_codec.py use-arguments` | [Optional arguments](../BlueprintText/docs/blueprint-text.md#optional-call-arguments) |
| Make function parameter defaults explicit, distinguishing empty from absent | `BlueprintText/asset_text_codec.py use-parameter-defaults` | [Optional arguments](../BlueprintText/docs/blueprint-text.md#optional-call-arguments) |
| Check argument inheritance, explicit overrides, reconstruction and cooked stripping | `python -B -m tools.BlueprintText.tests.acceptance Arguments` | [BPT maintenance checks](../BlueprintText/docs/blueprint-text-maintenance.md#choose-validation-by-the-change) |
| Check BPT bootstrap, shared provider reuse across project copies and overlay invalidation | `python -B -m tools.BlueprintText.tests.acceptance CleanProjectSupport` | [BPT maintenance checks](../BlueprintText/docs/blueprint-text-maintenance.md#choose-validation-by-the-change) |
| Read BPT graphs, exact node/pin details or local/component context without Unreal | `BlueprintText/graph_hierarchy.py` | [Source reading](../BlueprintText/docs/blueprint-text.md#read-graphs-without-unreal) |
| Find BPT calls, callback references and variable accesses in explicit source files | `BlueprintText/graph_references.py` | [Member-use search](../BlueprintText/docs/blueprint-text.md#find-member-uses) |
| Check nested BPT graphs with strict import, executable fixtures and preview | `python -B -m tools.BlueprintText.tests.acceptance NestedGraphs` | [Collapsed graph checks](../BlueprintText/docs/blueprint-text.md#collapsed-graphs) |
| Extract selected BPT nodes offline into a collapsed graph | `BlueprintText/blueprint_workspace.py Collapse` | [Workspace Collapse](../BlueprintText/docs/blueprint-workspace.md#extract-an-operation-into-a-collapsed-graph) |
| Check Collapse with strict Apply and executable isolated fixtures | `python -B -m tools.BlueprintText.tests.acceptance CollapseGraphs` | [Collapsed graph checks](../BlueprintText/docs/blueprint-text.md#collapsed-graphs) |
| Import/export supported Actor/ActorComponent/Widget/direct UObject/function-library Blueprints, batch mutually referencing assets, or export preview images/UI labels | `BlueprintText/asset_text.py` | [BlueprintText](../BlueprintText/docs/blueprint-text.md#schema-2-blueprints) |
| Check Blueprint Function Libraries, two Actor consumers, signature changes and cook | `python -B -m tools.BlueprintText.tests.acceptance FunctionLibrary` | [Function libraries](../BlueprintText/docs/blueprint-text.md#blueprint-function-libraries) |
| Import and execute the reusable INI parser in a disposable project | `python -B -m tools.BlueprintText.tests.acceptance IniParser` | [INI parser validation](../BlueprintText/Library/IniFileParser/integration.md#validation-and-maintenance) |
| Validate the sectioned INI parser and flat compatibility in a disposable project | `python -B -m tools.BlueprintText.tests.acceptance SectionedIniParser` | [INI parser validation](../BlueprintText/Library/IniFileParser/integration.md#validation-and-maintenance) |
| Check asset-text round trips in a disposable prepared project | `python -B -m tools.BlueprintText.tests.test_asset_text_roundtrip` | [Blueprint checks](../BlueprintText/docs/blueprint-text.md#checks) |
| Check inherited and overridden child-actor defaults across repeated BPT imports | `python -B -m tools.BlueprintText.tests.acceptance ComponentDefaults` | [BPT maintenance checks](../BlueprintText/docs/blueprint-text-maintenance.md#choose-validation-by-the-change) |
| Check component Blueprint export/import, reflected defaults and rejected Actor construction state | `python -B -m tools.BlueprintText.tests.component_blueprint_acceptance` | [BPT maintenance checks](../BlueprintText/docs/blueprint-text-maintenance.md#choose-validation-by-the-change) |
| Check native CDO default-subobject preservation and legacy-source rejection | `python -B -m tools.BlueprintText.tests.acceptance NativeDefaults` | [BPT maintenance checks](../BlueprintText/docs/blueprint-text-maintenance.md#choose-validation-by-the-change) |
| Render a compact Blueprint graph offline, with technical type links in Details / Full | `BlueprintText/render_graph.py` | [BlueprintText](../BlueprintText/docs/blueprint-text.md) |
| Generate graph/widget previews and an index with automatic node comparison for changed snapshots | `BlueprintText/render_preview_index.py` | [Batch preview index](../BlueprintText/docs/blueprint-text.md#browse-a-set-of-blueprints) |
| Preview an exported HUD layout and copy review adjustments | `BlueprintText/render_widget.py` | [HUD preview](../BlueprintText/docs/blueprint-text.md#hud-widget-preview) |
| Create a mod skeleton | `python -B -m tools.voyage_tools new-mod` | [Mod setup](mod-setup.md) |
| Copy projects, refresh sources, run editor checks, cook and pack containers | `voyage_tools` | [Shared mod pipeline](mod-setup.md#shared-mod-pipeline) |
| Check shared copy, editor-test and cook-failure boundaries offline | `python -B -m unittest tools.voyage_tools.tests.test_pipeline tools.voyage_tools.tests.test_build` | [Shared mod pipeline](mod-setup.md#shared-mod-pipeline) |
| Check saved BPT calls through fresh-copy preparation and shared cook | `voyage_tools/tests/cook_acceptance.py` | [Shared cook maintenance checks](mod-setup.md#shared-cook-maintenance-checks) |
| Validate a changed settings schema or default INI | `python -B -m tools.voyage_tools validate-settings` | [INI preparation](mod-setup.md#runtime-ini-preparation) |
| Get the installed Steam build ID | `python -B -m tools.mappings --fingerprint` | [Mappings](../mappings/docs/mappings.md) |
| Read the installed game's main-menu version from its executable | `python -B -m tools.mappings version` | [Mappings](../mappings/docs/mappings.md#read-the-installed-games-display-version) |
| Find or inspect cooked assets | `python -m tools.voyage_tools find` or `inspect` | [Asset inspection](../voyage_tools/docs/asset-inspection.md) |
| Search PAK indexes, read text or extract one file | `python -B -m tools.voyage_tools paks find`, `paks read`, `paks extract` or `Game.open().open_paks()` | [PAK reader](../voyage_tools/docs/asset-inspection.md#read-pak-files) |
| Find persistent IDs in a Voyage world save (`.sav`) by item, class or cell | `python -B -m tools.saves find` | [Find actors](../saves/docs/voyage-save.md#find-actors) |
| Inspect or compare an actor and its replacement links across saves | `python -B -m tools.saves actor` | [Inspect an actor](../saves/docs/voyage-save.md#inspect-an-actor) |
| Unpack a compressed Voyage world slot to GVAS | `python -B -m tools.saves unpack` | [Unpack](../saves/docs/voyage-save.md#unpack) |
| Find field owners or inspect USMAP type and enum declarations | `python -m tools.voyage_tools schema` | [Asset inspection](../voyage_tools/docs/asset-inspection.md#find-an-asset-or-query-mappings) |
| Summarize a Blueprint | `python -m tools.voyage_tools inspect PACKAGE --view logic` | [Asset inspection](../voyage_tools/docs/asset-inspection.md) |
| Retrieve one asset JSON or package inventory | `python -m tools.voyage_tools inspect PACKAGE --save` or `find --save` | [Asset inspection](../voyage_tools/docs/asset-inspection.md) |
| Index saved Unreal assets without a build or installation | `python -m tools.asset_nav index-project ID` or `index-project --all` | [Project catalogs](../asset_nav/examples/projects.md#index-a-project) |
| Find source dependencies, inspect stubs and compare project and build inventories | `python -m tools.asset_nav projects`, `project-users PACKAGE`, `project-diff ID` or append `--project ID` to an asset query | [AssetNav saved projects](../asset_nav/AGENTS.md#saved-projects) |
| Index a cooked mod or refresh its snapshot | `python -m tools.asset_nav index-mod ID FILE.utoc [FILE.utoc ...]` | [Mod catalogs](../asset_nav/examples/mods.md#index-a-build) |
| Register standalone or additional mod PAKs | `python -m tools.asset_nav index-pak ID FILE.pak [FILE.pak ...]` | [PAK registration](../asset_nav/examples/mods.md#pak-files) |
| Find mounted files and competing providers | `python -m tools.asset_nav paks [FRAGMENT]` or `paks --conflicts` | [PAK files](../asset_nav/examples/mods.md#pak-files) |
| Search settings, JSON, plugin descriptors and translations | `python -m tools.asset_nav pak-search [TEXT]` | [PAK contents](../asset_nav/examples/mods.md#search-pak-content) |
| Trace primary IDs to registered objects and package providers | `python -m tools.asset_nav registry --package PACKAGE` or `registry --primary TYPE:NAME` | [Asset registrations](../asset_nav/examples/mods.md#asset-registrations) |
| Review conflicts and consumers across mods or query selected providers | `python -m tools.asset_nav mods`, `mod-users PACKAGE` or append `--mod ID` to an asset query | [AssetNav cooked mods](../asset_nav/AGENTS.md#cooked-mods) |
| Search stock dependencies and consumers, trace a path or inspect a link | `python -m tools.asset_nav find/refs/users/path/evidence/unresolved` | [AssetNav graph](../asset_nav/examples/assets.md#stock-asset-graph) |
| Inspect stock exports, resolve properties or search for overrides | `python -m tools.asset_nav objects/props/get/search` | [AssetNav properties](../asset_nav/examples/assets.md#stock-asset-properties) |
| Find candidate field paths to a widget instance | `python -m tools.asset_nav access <root-package> <target-package>` | [AssetNav instance access](../asset_nav/examples/widgets.md#instance-access-paths) |
| Trace Blueprint calls, property accesses and event bindings | `python -m tools.asset_nav functions/logic/calls/callers/reads/writes/bindings` | [AssetNav logic](../asset_nav/examples/blueprints.md#blueprint-logic) |
| Follow Blueprint delegate parameters to subscriptions and removals | `python -m tools.asset_nav bindings` | [AssetNav delegate arguments](../asset_nav/examples/blueprints.md#blueprint-delegate-arguments) |
| Follow Blueprint call chains, event entries and inherited implementations | `python -m tools.asset_nav calltree/callpath` | [AssetNav call paths](../asset_nav/examples/blueprints.md#blueprint-call-paths) |
| Trace Blueprint inputs, output destinations and local assignments | `python -m tools.asset_nav arguments/origins` | [AssetNav arguments and local values](../asset_nav/examples/values.md#blueprint-arguments-and-local-values) |
| Inspect Blueprint branches and writes reaching an offset | `python -m tools.asset_nav flow` or `origins --at` | [AssetNav control flow](../asset_nav/examples/values.md#blueprint-control-flow) |
| Trace Blueprint results and changes across calls | `python -m tools.asset_nav origins --hops` or `effects` | [AssetNav values and effects](../asset_nav/examples/values.md#blueprint-values-and-effects-across-calls) |
| Trace base classes, inspect USMAP fields or find reflected functions | `python -m tools.asset_nav lineage/fields/methods/method` | [AssetNav reflection](../asset_nav/examples/native.md#reflected-classes-and-functions) |
| Inspect native dispatch and find subscription sites by callback or event | `python -m tools.asset_nav native/native-sites` | [AssetNav native evidence](../asset_nav/examples/native.md#native-calls-and-subscriptions) |
| Browse an offline snapshot of the stock graph | `python -m tools.asset_nav view <package>` | [AssetNav graph](../asset_nav/examples/assets.md#stock-asset-graph) |
| Compare stock catalogs and locate mod evidence for review | `python -m tools.asset_nav compare <before> [after]` | [AssetNav comparisons](../asset_nav/examples/updates.md#compare-steam-builds) |
| Build or resume the stock graph and diagnose unreadable exports | `python -m tools.asset_nav build` | [AssetNav catalog](../asset_nav/catalog.md#stock-package-catalog) |
| Extract one cooked package | `python -m tools.voyage_tools extract PACKAGE` | [Asset inspection](../voyage_tools/docs/asset-inspection.md) |
| Export a stock or local Unreal model | `python -B -m tools.glb.export` | [Model export](../voyage_tools/docs/model-export.md) |
| Inspect cooked StaticMesh slots, rendering LODs, Nanite and ray tracing | `python -m tools.voyage_tools mesh PACKAGE` | [StaticMesh tools](../voyage_tools/docs/static-mesh-assets.md) |
| Export material samples or a contact sheet | `python -m tools.voyage_tools materials`, `export_materials()` | [Material export](../voyage_tools/docs/material-export.md) |
| Inspect a GLB or owning model registry | `glb/inspect_glb.py` | [GLB tools](../glb/docs/glb-tools.md) |
| Select whole triangles on one side of a mesh-local plane | `glb/select_glb.py` | [GLB selection](../glb/docs/glb-tools.md#select-whole-triangles) |
| View a rigid GLB offline with PBR materials or neutral geometry | `python -m tools.voyage_tools preview-model`, `preview_model()` | [Interactive GLB](../glb/docs/glb-tools.md#interactive-preview) |
| Render a GLB to PNG | `glb/preview_glb.py` | [GLB tools](../glb/docs/glb-tools.md) |
| Preview imported material swatches | `glb/preview_material_glb.py` | [GLB tools](../glb/docs/glb-tools.md) |
| Convert an authored Blender hierarchy to GLB | `glb/export_blender_glb.py` | [GLB tools](../glb/docs/glb-tools.md) |
| Verify a material-library GLB | `glb/verify_material_library.py` | [GLB tools](../glb/docs/glb-tools.md) |
| Resolve reviewed mappings | `python -B -m tools.mappings --resolve` | [Mappings](../mappings/docs/mappings.md) |
| Generate offline mappings and primary asset settings and check coverage | `python -B -m tools.mappings` | [Mappings and prerequisites](../mappings/docs/mappings.md#capture-mappings) |
| Refresh primary asset settings for a reviewed USMAP | `python -B -m tools.mappings --primary-assets-only` | [Primary asset profile](../mappings/docs/mappings.md#primary-asset-profile) |
| Refresh selected native class defaults for a reviewed USMAP | `python -B -m tools.mappings --native-defaults-only` | [Native constructor defaults](../mappings/docs/mappings.md#native-constructor-defaults) |
| Register a reviewed mapping, correct the same build or update its profile | `python -B -m tools.mappings register` | [Registration](../mappings/docs/mappings.md#registration) |
| Maintain the jmap fork | Cargo in the fork checkout | [jmap maintenance](../voyage_tools/docs/toolchain-maintenance.md#jmap-fork) |
| Validate a mapping candidate | `python -B -m tools.mappings --validate <usmap>` | [Mappings](../mappings/docs/mappings.md) |
| Supply native primary IDs during project cook | `VoyagePrimaryAsset.h` in the project's Voyage module | [Voyage primary assets](../voyage_tools/docs/release-build.md#voyage-primary-assets) |
| Read a native project DataAsset and its owned objects for cooked-state comparison | `python -B -m tools.project_assets read-data-asset` | [Native readback](../project_assets/docs/data-asset-readback.md) |
| Package explicitly mapped extra files and verify their PAK mount paths and bytes | `python -B -m tools.voyage_tools pak` | [Additional-file PAK](../AssetPackaging/docs/pak-files.md) |
| Prepare Python dependencies and CUE4Parse | `python -m tools.voyage_tools.prepare` | [Python build setup](../voyage_tools/docs/release-build.md#prepare-a-checkout) |
| Prepare stock extraction and standalone container checks | `python -m tools.voyage_tools.prepare retoc` | [Toolchain maintenance](../voyage_tools/docs/toolchain-maintenance.md#voyage-tools-setup) |
| Build the retoc executable for fork tests | `python -m tools.voyage_tools.prepare retoc-cli` | [CLI compatibility](../voyage_tools/docs/toolchain-validation.md#retoc-import-compatibility) |
| Prepare model and material export or test a local toolchain fork | `python -m tools.voyage_tools.prepare cue4parse viewer`, `--sources`, `--output` | [Exporter and private builds](../voyage_tools/docs/toolchain-maintenance.md#exporters-and-private-builds) |
| Read stock or candidate exports from Python | `Game.open().open_assets()` | [Game and candidate assets](../voyage_tools/docs/release-build.md#read-game-and-candidate-assets) |
| Read one cooked header and its export stream in Python | `read_cooked(header)` | [Cooked package readback](../voyage_tools/docs/asset-inspection.md#read-a-loose-cooked-package) |
| Read exact inventory entries with per-export errors | `reader.inspect(path)` | [Strict inspection](../voyage_tools/docs/asset-inspection.md#strict-python-inspection) |
| Test both retoc import layouts against a stock package | `python -m tools.voyage_tools.check_retoc` | [Compatibility](../voyage_tools/docs/toolchain-validation.md#retoc-import-compatibility) |
| Verify CUE4Parse against installed stock samples | `python -m tools.voyage_tools.check_inspection` | [Reader controls](../voyage_tools/docs/toolchain-maintenance.md#reader-controls) |
| Build a candidate ZIP and release manifest | Command in `mods/<Mod>/AGENTS.md` | [Results and troubleshooting](../voyage_tools/docs/release-build.md#release-producers) |
| Refresh editable stock Blueprints and build the saved project | `PatchMod.build(refresh_blueprints=True)` | [Importing editable stock Blueprints](../voyage_tools/docs/release-build.md#importing-editable-stock-blueprints) |
| Inherit a relocated game Blueprint at its original path and optionally preserve placed instances | `PatchMod.inherit(package, parent=..., preserve_instances=True)` | [Cooked Blueprint inheritance](../voyage_tools/docs/release-build.md#inheriting-a-cooked-game-blueprint) |
| Import stock DataAssets with automatic VoyageItem declarations and targeted reference edits | `mod.import_data_asset(package)`, `replace`, `redirect_map_entry` | [Editable stock DataAssets](../voyage_tools/docs/release-build.md#importing-editable-stock-dataassets) |
| Refresh an editable Nanite mesh from game assets | `mod.derive_static_mesh(package, recipe=...)` | [Derived StaticMeshes](../voyage_tools/docs/release-build.md#derived-staticmeshes) |
| Require decoded Nanite triangles in a shipped project mesh | `mod.require_static_mesh(package, min_nanite_triangles=1)` | [Packed StaticMesh checks](../voyage_tools/docs/release-build.md#packed-staticmesh-checks) |
| Run a maintained Voyage Tools project's editor checks | `python -m tools.voyage_tools.editor_tests <project.uproject>` | [Editor tests](../voyage_tools/docs/release-build.md#editor-tests) |
| Verify an IoStore container | `python -B -m tools.voyage_tools verify-container` | [Container verification](../voyage_tools/docs/release-build.md#release-container-verification) |
| Inspect the installed game and mods | `python -B -m tools.voyage_tools status` | [Release installation](../voyage_tools/docs/release-installation.md) |
| Validate or install a Python candidate | `python -m tools.voyage_tools.install` | [Python candidates](../voyage_tools/docs/release-installation.md#python-candidates) |
| Retain the selected ZIP and original manifest | `python -B -m tools.voyage_tools retain` | [Local handoff](../voyage_tools/docs/release-installation.md#release-installation) |
| Preview or apply recovery after an interrupted install | `python -B -m tools.voyage_tools recover` | [Recovery](../voyage_tools/docs/release-installation.md#interrupted-installations) |
| Prepare a Nexus draft, verify or publish a retained release, plan a branch switch, or edit page text | `python -B -m tools.nexus --key-file <path> <command>` | [Nexus CLI](../../docs/nexus-publication-knowledge.md) |
| Inspect the shipping executable | `python -m tools.native_access names` | [Executable inspection](../native_access/docs/executable-inspection.md) |
| Diagnose one native instruction window | `python -B -m tools.native_access members` | [Executable inspection](../native_access/docs/executable-inspection.md) |
| Run an external tool, publish a .NET project or bootstrap Python wheels | `tools.runtime.commands` | [External programs](maintenance.md#external-programs) |
| Bound a failing native process | `python -B -m tools.voyage_tools diagnose` | [Toolchain validation](../voyage_tools/docs/toolchain-validation.md) |
| Publish or repair canonical binaries | `python -B -m tools.voyage_tools.prepare` | [Toolchain maintenance](../voyage_tools/docs/toolchain-maintenance.md) |
| Prepare or repair UAssetAPI and UAssetGUI | `python -m tools.uasset prepare both` | [Fork maintenance](../uasset/docs/uasset.md#prepare-the-forks) |
| Export UAssetAPI source for development | `python -m tools.uasset source <output>` | [Fork maintenance](../uasset/docs/uasset.md#prepare-the-forks) |
| Install a mapping for interactive GUI diagnostics | `python -m tools.uasset install-mapping <usmap>` | [Diagnostics](../uasset/docs/uasset.md#diagnostics) |
| Test GUI JSON conversion | `python -m tools.uasset roundtrip <asset> <usmap>` | [JSON round trip](../uasset/docs/uasset.md#json-round-trip) |
| Stress-inspect GUI asset parsing | `UAssetGUI.exe --portable stress-open` | [Stress inspection](../uasset/docs/uasset.md#stress-inspection) |
| Run toolchain regressions | `python -B -m unittest discover -s tools/voyage_tools/tests -t .` | [Toolchain validation](../voyage_tools/docs/toolchain-validation.md) |
| Inspect checkout files, export a revision or prepare a fork | `tools.repository.Repository`, `checkout_fork()` | [Git API](../repository/docs/repository-git-coordination.md#python-git-api) |
| Coordinate Git mutations | `python -B -m tools.repository` | [Git coordination](../repository/docs/repository-git-coordination.md) |
| Start or finish an explicit agent-work measurement | `python -B -m tools.repository.measure` | [Agent work measurement](../repository/docs/agent-work-measurement.md) |
