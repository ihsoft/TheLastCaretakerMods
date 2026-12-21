# Maintaining BlueprintText

Use this guide for BPT tool development and specialist review, under the
[ownership and decision rule](../../../docs/blueprint-text-maintenance-rule.md).
Ordinary mod work starts with the [workspace workflow](blueprint-workspace.md).
This guide selects existing contracts and checks; it does not add preflights
to successful authoring cycles.

## Find the owning boundary

| Question | Owning contract |
| --- | --- |
| Which project state is authoritative, and what belongs in Git? | [Workspace source and Git review](blueprint-workspace.md#source-of-truth-and-git), [project ownership](../../../docs/unreal-project-rule.md). |
| Which Blueprint state can cross the boundary? | [Schema 2](blueprint-text.md#schema-2-blueprints), including typed defaults, components, object identity and explicit unsupported state. Schema 1 is a narrower example format. |
| Who owns conflict checks, batching, backups and recovery? | [Workspace coordination and Apply](blueprint-workspace.md#workspace-coordination). Lower-level ImportBatch is not a filesystem transaction. |
| Where do native classes and other dependencies come from? | [Editor support](../../UnrealEditorSupport/docs/unreal-editor-support.md) and the consuming project. Preparation does not reconstruct stock gameplay or arbitrary assets. |
| How should a graph be decomposed? | [Graph design](../../../docs/blueprint-graph-design-rule.md); [Collapse](blueprint-workspace.md#extract-an-operation-into-a-collapsed-graph) performs the supported mechanical extraction. |
| What can an agent inspect without Unreal? | [Compact graph reading and exact details](blueprint-text.md#read-graphs-without-unreal), the workspace manifest and relevant editable source. |
| What does the user see, and what does it establish? | [Workspace Preview](blueprint-workspace.md#hand-off-the-preview), [graph review](blueprint-text.md#review-mode), [widget preview](blueprint-text.md#hud-widget-preview). Presentation is not execution. |
| How are reusable UObject sources distributed? | [CopyAsset](blueprint-workspace.md#copy-a-native-library-asset) and the [INI library](../Library/IniFileParser/AGENTS.md). Each consumer owns its imported copy. |

Keep three comparisons distinct: the current saved package against the accepted
workspace baseline detects conflicts; desired JSON against a fresh-process export
checks represented state; the original review snapshot against the current proposal
supplies the preview diff. Successful Apply advances the accepted baseline without
erasing the review baseline. None of these comparisons establishes gameplay
equivalence or preservation outside the supported envelope.

## Reviewed alternatives

Keep a short list of assessed alternatives with the scope, current conclusion
and a useful reason to revisit. Update an entry when the assessment changes;
keep experiment logs and generated comparisons outside this guide. These are
task-specific conclusions, not a ranking or a closed list of possible solutions.

| Alternative | Assessment scope | Current conclusion | Reason to revisit |
| --- | --- | --- | --- |
| Mermaid 12.4.1 (Dagre and ELK) | Blueprint graph layout and readability with matching cards and links, both directions, individual nodes and BPT-prepared grouping/formulas. VS Code integration, editing and change review are outside this assessment. | Keep BPT for the current review workflow: the comparison did not establish sufficient benefit to justify migration or a maintained export. | A concrete exchange consumer, a new review need, or relevant evidence of a readability or maintenance benefit. |
| elkjs 0.12.2, Layered | Direct layout of BPT cards with fixed ports in both directions. | Keep the BPT layout. ELK reduced crossings on one branch-heavy graph but merged unrelated tracks and roughly doubled the area of a larger graph. | A configuration preserving separate choices and compact execution chains. |
| libavoid-js 0.5.0 | Execution routing on BPT positions, including explicit output separation and loop checkpoints. | Keep the BPT router. The hybrid reduced some crossings but failed the track spacing and join checks in 32 of 192 review variants. | A router that enforces minimum separation outside the shared destination stem. |

## Choose validation by the change

Use the [test scope rule](../../../docs/testing-rule.md) to choose retained coverage.
The table below routes affected changes to existing checks; it is not an
unconditional full-suite checklist. Run focused existing checks first.
Broaden to the affected consumers when shared
comparison, representation or transaction behavior changes. Offline checks use
synthetic fixtures and mocked engine work; they do not replace engine acceptance.
Run Python checks with `python -B <test path>` and select an installed interpreter
explicitly if `python` resolves to a Windows Store alias. Temporary output belongs
under `Tmp/BlueprintText/`; a temporary-directory access failure is an environment
failure to resolve before interpreting the suite's result.

| Changed boundary | Relevant checks |
| --- | --- |
| Compact/native encoding, defaults, identity | [Codec](../tests/test_asset_text_codec.py), [object relocation](../tests/test_object_relocation.py), then [schema-2 round-trip acceptance](blueprint-text.md#checks) for engine-facing representation changes. |
| Workspace transactions, conflict detection, recovery, preparation | [Offline workspace checks](../tests/test_blueprint_workspace.py), then an isolated public Export/edit/Apply/reopen cycle for changes affecting actual engine work. Include the affected failure/recovery path. [Clean-checkout acceptance](../tests/acceptance.py) covers legacy mandatory BPT references with absent plugin directories, declared native support, saved custom call nodes, shared reuse across copies, overlay invalidation, public source-mode reuse, changed Apply and cook. |
| Authoring dependencies across a fresh mod build | [Shared cook acceptance](../../docs/mod-setup.md#shared-cook-maintenance-checks) checks compiled BPT calls and arguments after source-only copying and shared cook, plus missing-provider rejection. Run for changes to this integration, not for each mod release. |
| Ready-provider packaging and C++ project compatibility | [Support tests](../../UnrealEditorSupport/tests/test_editor_support.py), [provider reuse tests](../../UnrealEditorSupport/tests/test_project_support.py), then [C++ consumer acceptance](../tests/acceptance.py) and the [project without C++ test](../../UnrealEditorSupport/tests/acceptance.py). |
| Hierarchy or extraction | [Nested-graph checks](../tests/test_nested_graphs.py), [Collapse checks](../tests/test_collapse_graphs.py), including JSON boundary names through the Python CLI; [engine runners](blueprint-text.md#collapsed-graphs) cover reconstruction and bounded executable fixtures. |
| Source reading, compact fields or scoped details | [Inspection checks](../tests/test_graph_inspection.py): semantic fields, defaults, complete node/link coverage, pin order, exact drilldown, CLI compatibility and source isolation. |
| Member resolution, use search or declaration context | [Reference/context checks](../tests/test_graph_references.py) and [preview navigation](../tests/test_preview_graph_links.py): owner/scope/GUID identity, indirect-call classification, unresolved targets and source isolation. |
| Reflected native call templates | [Offline request/factory checks](../tests/test_call_templates.py), then [acceptance.py CallTemplates](../tests/acceptance.py): actual engine metadata, strict Apply/reopen, false overrides, pure/exec pins, required reference inputs and rejection recovery. The class setter fixture executes the imported graph on isolated objects, checking compatible writes, null clearing, missing/incompatible no-ops and instance isolation; unrelated internal setters remain rejected. |
| Transient call arguments, native default semantics and legacy migration | [Argument checks](../tests/test_call_arguments.py), codec/workspace/review checks, then [acceptance.py Arguments](../tests/acceptance.py): changed Apply, fresh export, independent execution, changed callee default, explicit equal/zero/false/empty, local/native/peer calls, direct legacy migration, physical BPT removal, ordinary editor compile/save/reopen, reconstruction and cook without editor node state. |
| Pure static Blueprint Function Libraries | [Offline library checks](../tests/test_function_library.py), then [acceptance.py FunctionLibrary](../tests/acceptance.py): external class hierarchy, two Actor consumers, reflected insertion, joint function/input rename, optional defaults, AddSource, fresh comparison, Preview and cooked editor-state stripping. |
| Component-template inherited values and overrides | [acceptance.py ComponentDefaults](../tests/acceptance.py), described below. A comparison using the same exporter alone can miss an incorrectly reconstructed inherited value. |
| Native component class substitutions | [Offline checks](../tests/test_component_class_overrides.py), then [acceptance.py ComponentClassOverrides](../tests/acceptance.py): create an override, verify actual CDO/instance classes and properties, edit a child, remove the override and recover from an incompatible class. Empty inherited handlers are accepted; nonempty SCS override records remain outside this contract. |
| Component Blueprint parents, editor tags and state | [component_blueprint_acceptance.py](../tests/component_blueprint_acceptance.py), with a new `--output` below `Tmp/BlueprintText` and optional `--engine`. Covers ActorComponent, SceneComponent and WidgetComponent through changed Apply, strict fresh comparison, independent reads of defaults, per-asset tags and stub role, an ordinary variable named RootComponent, rejected Actor construction state and whole-batch rollback. |
| Native CDO subobjects, inherited archetypes and legacy-source rejection | [Offline native-default checks](../tests/test_native_defaults.py), then [acceptance.py NativeDefaults](../tests/acceptance.py): changed Apply/reopen, external asset and nested-object values, constructor defaults, parent/child overrides, zero/null resets, rejection before package writes and independent cooked-package readback. |
| Structural review or field display | [Review comparison](../tests/test_graph_review.py), [Details](../tests/test_review_details.py), [review rendering](../tests/test_review_graph.py) and [batch preview](../tests/test_preview_index.py). Check both snapshots and source isolation. |
| Class defaults, components and import history | [Property preview](../tests/test_preview_properties.py). For changes to the Unreal catalog, also preview a tagged field with its local override removed and verify the resolved value against its parent or archetype. |
| Graph presentation, navigation or interactions | [Renderer and JavaScript checks](blueprint-text.md#checks), [editor scaffolding](../tests/test_editor_scaffolding.py), [expressions](../tests/test_graph_expressions.py), [function navigation](../tests/test_preview_graph_links.py), [node search](../tests/test_node_search.js). DOM stand-ins are not browser visual acceptance. |
| Widget input, resources or interaction | [Widget checks](blueprint-text.md#checks); resource collection changes also need an isolated Widget Blueprint export/Preview with its real dependencies. |
| Project model export or presentation | [Model checks](../tests/test_model_preview.py): reflections, non-uniform scale, normal direction, project/source isolation and explicit failures. Export changes also need public `ModelPreview` calls on an Actor assembly and an individual Static Mesh in a disposable project, plus rejection of an unsupported asset. Compare saved Content before/after; rendering is not gameplay or material-fidelity proof. |
| Existing DataAsset property edits | [DataAsset checks](../tests/test_data_asset_workspace.py) and workspace checks: untouched field serialization, owned identity/custom state, fresh reopen, late conflicts, rollback and review baselines. Native changes also need public ExportDataAsset/Apply on a disposable consumer, relevant scalar/structure/collection and owned-object edits, rejected nested references, and independent cooked comparison of all affected exports including untouched text histories/flags. Use the consumer validator where its declared change contract applies; otherwise construct the expected semantic changes explicitly. Do not make this a routine build preflight. |
| DataAsset comparison and display | DataAsset checks cover reference selection independent of Apply, read-only differences, incompatible snapshots and absent baselines. Check both Changes and Full asset against a real exported pair; the baseline label, before/after values and full-state highlights must agree. A stock label requires independently obtained stock data, not a reversed patch. |
| Native library copying and revision review | [Copy isolation/rollback](../tests/test_native_library.py), [Git snapshot checks](../tests/test_git_review.py), then actual native copies and revision exports. Parser integration exercises independent consumer paths and behavior after duplication. |
| Reusable Object behavior or INI parsing | [Object acceptance](blueprint-text.md#schema-2-blueprints) or the [INI integration suite](../Library/IniFileParser/integration.md#validation-and-maintenance), followed by consumer-specific game checks when runtime behavior changes. |

List the engine scenarios with `python -B -m tools.BlueprintText.tests.acceptance --help`.
Select one by name and provide a fresh `--output` directory under `Tmp/BlueprintText/`.
For inherited child-actor defaults, run

```powershell
python -B -m tools.BlueprintText.tests.acceptance ComponentDefaults `
  --output './Tmp/BlueprintText/test-component-defaults' `
  --engine '<selected engine root>'
```

The output directory must be new. The runner prepares an isolated project,
repeats changed Apply operations, checks inherited and overridden values in a
fresh engine process, and invokes a final Apply without further source edits. It returns a compact
result and retains evidence in that directory. On failure, inspect the reported
step and diagnostic; do not use a mod project as its fixture. Like all engine
checks, warn before launch and use its built-in shared queue. Specify
`--engine` consistently to override `paths.engine_root` in `voyage.local.toml`.

For a presentation-only change, offline fixtures and applicable viewer checks
are sufficient unless the claim depends on real browser layout or interaction;
then inspect that concrete behavior. Do not build Unreal or request game tests
for a change confined to offline review. Conversely, successful rendering cannot
accept a serializer change. Report exactly which boundary was checked and keep
per-run measurements and results in temporary evidence, not this guide.

## Cooked Blueprint checks

`python -B -m tools.BlueprintText.tests.acceptance Arguments`, `python -B -m tools.BlueprintText.tests.acceptance FunctionLibrary`, `python -B -m tools.BlueprintText.tests.acceptance NativeDefaults`
and the [shared cook test](../../docs/mod-setup.md#shared-cook-maintenance-checks)
use [Voyage Tools](../../voyage_tools/docs/asset-inspection.md#read-a-loose-cooked-package) to read
the cooked pairs through CUE4Parse. Prepare the reader with the same Python
interpreter you use to run the [queue](../../coordination/docs/unreal-coordination.md) and worker.
These fixtures require no game installation or game mappings.

```powershell
$python = python -B -c "import sys; print(sys.executable)"
& $python -B -m tools.voyage_tools.prepare cue4parse
& $python -B -m tools.BlueprintText.tests.acceptance NativeDefaults `
  --output './Tmp/BlueprintText/test-native-defaults' `
  --engine '<selected engine root>'
```

Use a fresh output directory for each run. The shared checker scans the
name table, imports and decoded exports for leaked editor state. Diagnostic
JSON contains the detached package tables and CUE4Parse export data.
NativeDefaults also checks the component owners, child template, nested
values and absence of redundant local overrides. Its `cooked-checked.json`
records the result alongside the parent and child readbacks.

## Finish the shared change

Update the existing owning guide and [catalog](../../docs/tool-catalog.md) if the public
interface changes. Preserve old inputs that remain supported, or describe an
explicit migration and its affected consumers. Keep source, previews and
runtime state distinct, including when a test expectation becomes obsolete.
Use [documentation ownership](../../../docs/repository-documentation-rule.md) for
durable conclusions and the normal [Git workflow](../../repository/docs/repository-git-coordination.md)
only after explicit commit authorization.
