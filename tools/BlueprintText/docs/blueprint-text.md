# BlueprintText format and tools

For new and existing mods, use the [workspace workflow](blueprint-workspace.md).
The interfaces below describe the format, lower-level tools and validation.
For shared tool changes and specialist reviews, use the
[maintenance guide](blueprint-text-maintenance.md).

BlueprintText (BPT) is the recommended bidirectional text interface for editing
Blueprint and DataAsset properties in an authoritative Unreal project. Its JSON
is temporary exchange/review state; native assets are committed, as defined by the
[source-of-truth and Git contract](blueprint-workspace.md#source-of-truth-and-git).
This document defines interchange capabilities, not a JSON-owned project model.
The shared builder is independent of any mod. Compact JSON and native Unreal
graph text are both available. Release packaging and installation remain separate.
BlueprintText exports saved project assets. New mods use the same shared tools
and describe their Blueprints directly rather than adding a per-mod graph builder.
Migration of an older producer remains a separate, owner-scoped task.

## DataAsset property snapshot

The workspace [DataAsset workflow](blueprint-workspace.md#edit-an-existing-dataasset)
exports a distinct `kind: dataAsset` document. It is not a Blueprint schema-1
example or schema-2 graph and must not pass through the Blueprint codec/importer.

```json
{
  "schema": 2,
  "kind": "dataAsset",
  "asset": "/Game/Data/ExampleItem",
  "objectName": "ExampleItem",
  "class": "/Script/Example.Item",
  "objects": {
    ".": {
      "class": "/Script/Example.Item",
      "properties": {
        "Weight": {"type": "float", "editable": true, "value": "300.000000"},
        "DroppedActor": {
          "type": "TSoftObjectPtr<UObject>",
          "editable": true,
          "value": "\"/Game/Mods/Example/BP_Dropped.BP_Dropped_C\""
        }
      }
    }
  }
}
```

The example abbreviates the property inventory: an actual export includes every
persistent reflected field, including inherited fields and values equal to defaults.
The `.` entry is the root; other keys identify existing owned objects relative to
that root. Each object retains its class and property inventory. Change only
`value` where `editable` is true. Identities, types, editability and inventories
are read-only. Omitting a field is an error, not a default reset.

Values use Unreal's native property text, as Blueprint property values do. This
covers numbers, booleans, enums, names, strings, localized text, object/class and
soft references, structures, arrays, maps and sets supported by the declared type's
native codec. Preserve the exported syntax and canonical formatting. For example,
floats retain their decimal formatting, structures use named members, and soft
paths include quotes inside the JSON string. `None` clears an object reference;
an empty dynamic array exports as an empty string, while an empty map uses `()`.
A fixed C++ array uses a JSON array of text values with unchanged length. A `_C`
suffix does not by itself make a property a class reference: its reflected type
remains authoritative. Localization lookup expressions remain expressions, not
resolved display text; use existing table identities/keys when relying on lookups.

Editable fields have `CPF_Edit`, excluding `CPF_EditConst`, deprecated,
transient and skipped-serialization fields. `EditDefaultsOnly` does not exclude
saved DataAsset/owned-object values from BPT. Other persistent fields are visible
as read-only; transient and skipped-serialization fields are omitted. Non-reflected
custom serialized state is preserved, not exposed as editable JSON. Unsupported
native text or unstable serialization causes an explicit failure.

Each selected `/Game` package must contain one existing `UDataAsset` root and its
owned objects. Values on existing owned objects are editable; creating, replacing,
deleting or renaming those objects is outside this contract. Keep instanced-object
links intact and edit the referenced object's entry. New non-null references,
including references inside collections/structures, must resolve to compatible
project objects/classes. BPT does not create dependency stubs. The saved package
must remain available: this snapshot does not reconstruct a missing asset or a
split package. Older soft-reference-only schema-1 workspaces require a fresh
`ExportDataAsset` from the saved project; do not upgrade them by changing the number.

## Schema 1: small examples

The envelope declares `schema`, `asset`, `parent`, `variables`, and `graphs`.
Currently it supports one `/Game` Blueprint, one `EventGraph`, and baseline
scalar declarations (`float`, `double`, `int`, `bool`, with zero defaults).
Compact factories are `event`, `call`, `sequence`, `getVariable`, and
`setVariable`. Links use `nodeId.pinAlias`; ordinary reflected calls use their
owner/function identity. See the complete [division example](../Examples/division.json).

Native mode uses the same envelope with an adjacent editable `.t3d` graph body
referenced by `bodyFile`. It preserves native node text more broadly, but does
not remove the envelope's Blueprint-level limitations. Conversion between the
two modes goes through a prepared Unreal project.

Neither schema is a general lossless exporter for arbitrary Blueprints.
Schema 1 rejects known unsupported state (including user functions, macros, timelines, custom
components, nonzero variable defaults and modified construction logic).
Compact mode additionally rejects unsupported node classes and
disabled nodes. Compact export rejects pin `DefaultObject` and `DefaultTextValue`
values that its string-only arguments cannot preserve, including values on hidden
or connected pins. The exact automatic `self` object of a static call remains
supported because Unreal recreates it. Use native graph format or schema 2 for
explicit object/text defaults; a rejected compact export does not write a result.
Other Unreal metadata is not comprehensively represented or
audited. Use schema 2 for the ordinary workspace workflow; use schema 1 only
for Blueprints whose complete state fits its narrower supported envelope.

The text is the full desired supported state: omitting a node deletes it.
Export editor changes before editing/importing text again. Import does not merge
concurrent edits. IDs are retained through an internal node-comment prefix;
removing that prefix in the editor can change the exported identity. Optional
nonzero positions are preserved; the offline viewer computes its own layout.

## Preparing a project and discovering operations

Run from the repository root with Python 3.11+ and an Unreal C++ build
toolchain. Pass `--engine` to override `paths.engine_root` in `voyage.local.toml`. **Prepare builds the editor module; catalogue refresh, import and
export launch UnrealEditor-Cmd. Warn the user before engine work.** These entry
points use the [shared Unreal queue](../../coordination/docs/unreal-coordination.md) and wait while an
editor is open. Do not close the user's editor without authorization. The
actions launch headless Unreal, not the graphical editor.

```powershell
$tool = './tools/BlueprintText/blueprint_text.py'
$run = './Tmp/BlueprintText/demo' # must be a new directory
python -B $tool Prepare --output $run
$project = Join-Path $run 'Project'
python -B $tool RefreshCatalog --project $project --force
python -B $tool SearchCatalog --query divide --limit 10
python -B $tool Import --project $project --input './tools/BlueprintText/Examples/division.json'
python -B $tool Export --project $project --asset /Game/BP_DivisionExample --format compact --output "$run/export.json"
python -B $tool Export --project $project --asset /Game/BP_DivisionExample --format native --output "$run/native.json"
```

Search is offline after refresh. It returns pin types, semantic aliases and a
copyable compact node template; `--format native` returns engine-generated native
insertion text instead. The initial catalogue covers callable/pure functions in
`KismetMathLibrary` and `flow.sequence`, not all Unreal editor actions. It records
the engine version; refresh after changing engines. Discovery does not guarantee
that every catalogued function works in every graph context.

Disposable projects, working exports and engine logs for these lower-level
examples stay below `Tmp/BlueprintText/`. This does not set the storage location
of maintained mod projects or their source assets.
Assets are saved under the prepared project's `Content`. Import compiles before
saving and reports errors with log paths. On failure inspect that diagnostic;
do not bypass an unsupported-state rejection. `--help` lists the parameters. Search the catalogue for node templates. The `Simulate*` actions are test fixtures only.

## Schema 2: Blueprints

[asset_text.py](../asset_text.py)
exports a complete supported Blueprint as compact JSON. It carries event and
function graphs (including construction logic), native variable descriptions,
CDO defaults and native default subobjects, Blueprint/graph properties, component object trees and templates,
native node properties and typed pins. Original object names and GUIDs are retained. Class
aliases and shared pin templates reduce repetition without replacing the native
property values. Some fields deliberately remain Unreal property text.

New exports address each `pinTemplates` entry by a SHA-256 key derived from its
complete pooled metadata. Adding or removing a different template leaves existing
`pin.type` references unchanged. This is a deduplication key, not an asset-integrity
check. Keys remain opaque document-local references: existing `p0`, `p1`, or
manually assigned keys still import and compare correctly, and editing metadata
does not require manually recalculating its key. Export/canonicalization assigns
the content keys, producing a one-time key change for older documents. Per-pin
identity, names, direction, links and defaults remain outside the pool.

`asset` identifies the package, not the object's full path. Export locates the
single Blueprint inside that package and rejects missing or ambiguous Blueprint
objects. When its name differs from the package basename, optional `objectName`
preserves that name; import recreates it without renaming the package. Omit
`objectName` when both names match. This also preserves generated-class identities
used by dependent Blueprints.

### Editor asset tags

Schema 2 carries the Blueprint object's editor metadata in the optional
`assetMetadata` string map. Keys follow Unreal name semantics. Values are
opaque strings, including empty strings, leading zeros and literal asset paths.
Preserve the map as exported. It covers tags returned by
`EditorAssetLibrary.get_metadata_tag_values` on the asset itself. Package,
generated-class, CDO and subobject metadata are outside this contract.
`BlueprintText.Role` is reserved and has a separate representation.

Optional `editorRole: "stub"` preserves the asset's `BlueprintText.Role` editor
metadata through export/import. No other role value is currently supported;
absence means unclassified. This is a declaration by the asset creator, not an
inference about the asset's completeness or release ownership. See the
[workspace stub workflow](blueprint-workspace.md#editor-stub-identity).

#### Import edit history

An importer may set the string tag `BlueprintText.ImportEdits` on the Blueprint
before saving. BPT preserves it through the ordinary metadata path. Only the
[property preview](blueprint-workspace.md#review-blueprint-properties) interprets
its contents. The tag describes actual replacements made during import.
Omit it when there were none. Keep it unchanged during subsequent authoring.

```json
{
  "schema": 1,
  "edits": [
    {
      "owner": {"kind": "classDefaults"},
      "property": "Limit",
      "before": 20,
      "after": 60,
      "inheritedFrom": "/Game/Example/BP_Base"
    },
    {
      "owner": {"kind": "component", "name": "Display", "guid": "78541422D57445818E1C91BC7AE33CDD"},
      "property": "Offset",
      "before": [0, 1, 2],
      "after": [0, 4, 2]
    }
  ]
}
```

Each owner and exact reflected property name may occur once. Use matching
finite numbers or three-number XYZ arrays for `before` (effective stock value)
and `after` (value written by the importer). Optional `inheritedFrom` identifies
the original supplying ancestor by package path. It is historical context.

| Owner kind | Identity |
| --- | --- |
| `classDefaults` | This Blueprint's class default object. |
| `component` | SCS variable GUID (32 hexadecimal digits or standard hyphenated form) and internal variable name. Preview follows the GUID to the node's template. A reused name cannot substitute for a missing GUID. |
| `native` | `name` is the default subobject path relative to the CDO, e.g. `Sensor` or `Mount.Sensor`. |

The history supplies neither a current value nor a complete comparison with
the game. A malformed or unsupported record leaves the ordinary property view
available with a warning. An unresolved owner or field is explicitly marked.

### Supported Blueprint families

The import/export boundary is an ordinary Actor-derived, ActorComponent-derived
or Widget Blueprint with
a native or available Blueprint parent, or a normal Blueprint directly derived
from `/Script/CoreUObject.Object`, or a pure static Blueprint Function Library
as described below. Other UObject families and direct-Object Blueprint
inheritance are not yet covered. A direct Object or component Blueprint omits `root`,
`components` and `widget`; these sections are rejected on import. It retains
member variables (including containers), CDO defaults and ordinary function
graphs through the same schema-2 path. Actor-only CDO exclusions do not apply
to these families: a string variable named `RootComponent` remains an ordinary variable.

Component Blueprints include ActorComponent, SceneComponent and WidgetComponent
parents. Their K2 graphs, inherited CDO property overrides and supported native
default subobjects use the existing representations. A WidgetComponent Blueprint
is not a Widget Blueprint: its `WidgetClass` refers to the separate asset that
owns the UI tree. Export both to review the component's logic and the referenced
widget together. Components do not acquire an Actor construction tree.

Actor component trees include SCS nodes, component templates and
their owned objects, including child-actor templates. Inherited component
overrides, macro definitions, timelines, extensions and arbitrary nested node
objects are rejected. Ordinary K2 collapsed graphs, widget trees and implemented
interfaces use the explicit representations described below. Required parent classes, native classes
and external asset dependencies must already
exist in the prepared project. A blank project does not supply game
classes or assets. This is an uncooked editor-asset workflow.

Editor dependency placeholders are not the full stock game assets. A successful
round-trip of a placeholder or function donor does not validate replacement of
the cooked stock package. Maps, fonts, textures, Input Actions and Input Mappings
are dependencies or separate asset types, not Blueprint conversion targets.

For direct Object Blueprints, create instances with `Construct Object from Class`, provide an `Outer`, and
keep a reference alive through the last use. A synchronous function can pass the
construction result directly to its consumers; a member variable is not required
solely to hold that result. Later callbacks or deferred work need a reference
whose lifetime covers those uses. Each instance owns its own variables;
`Outer` alone is not a lifetime guarantee.
File loading remains a normal callable runtime dependency, not a feature
provided by UObject support itself.

For source distribution use the workspace's [AddSource operation](blueprint-workspace.md#add-a-reusable-uobject-source).
The lower-level offline equivalent is
`asset_text_codec.py relocate source.json --asset /Game/Mods/Example/BP_Utility --output copy.json`.
It requires a new output file and has the same bounded reference handling.
`python -B -m tools.BlueprintText.tests.acceptance BlueprintObjects` exercises relocation into two packages, source-package
absence, round-trip import/export and Blueprint execution in a disposable project
prepared with `blueprint_text.py Prepare`. It covers Object
functions/defaults, a string map, an Actor consumer constructing two instances,
independent member values and a retained reference across garbage collection.
These are editor tests, not cooked-game validation.

### Empty and absent graphs

Graph contents, graph identity and Blueprint identity are separate:

| State | Meaning |
| --- | --- |
| Disabled starter event | The node is still stored, with disabled state; it has not been removed. |
| Isolated pure computation with no consumed result | Its presence does not establish executed work; it still counts as a stored node. |
| FunctionEntry | The function's entry and declaration boundary, not a standalone operation. Its signature may still be needed by callers. |
| Graph record with no nodes | The graph still exists. Zero nodes does not mean Removed in review. |
| Graph absent from the proposed `graphs` array | That graph is absent; review can show its removal when it existed in Before. The Blueprint itself can remain. |

A Blueprint with `graphs: []` can still supply a referenced class/package
identity, inherited behavior, CDO/native defaults and SCS/components. Absence of
authored graphs does not establish that the Blueprint is unused or removable.
See the [semantic preservation rule](../../../docs/blueprint-graph-design-rule.md#preserve-execution-semantics)
before removing graph content or parent calls.

### Blueprint Function Libraries

Schema 2 supports stateless libraries whose exact parent is
`/Script/Engine.BlueprintFunctionLibrary` and whose `properties.BlueprintType`
is `BPTYPE_FunctionLibrary`. Their ordinary function entries retain both
`FUNC_Static` and `FUNC_BlueprintPure` in `ExtraFlags`; graph identity, parameter
types, local variables, results and external class references use the existing
representations. Member variables, instance defaults, component/widget state,
event graphs and implemented interfaces are rejected. Impure library functions,
library subclasses and other UObject families are outside this boundary.

Use a library for shared pure calculations or predicates, called by name with
their inputs. Consumers do not construct an instance, locate a manager or obtain
a CDO manually. Preserve Unreal's generated hidden target/world-context pins in
the complete source; these are engine implementation details, not extra authored
graph operations. Preview keeps the implicit CDO reference in Details, not on
the card. Connect the Actor input in predicates such as `IsLarge(Actor)`.

Start a new library with the empty shared source:

```powershell
python -B tools/BlueprintText/blueprint_workspace.py AddSource --project $project --workspace $work `
  --source './tools/BlueprintText/Library/BFL_FunctionLibrary.json' `
  --asset '/Game/Mods/Example/BFL_Types'
```

Author its function graphs in the staged source, then use ordinary Apply.
AddSource also relocates an exported supported library; as with Object sources,
it retains its object identity and rewrites owned references, not string data.
External Blueprint classes must already exist in the project. An existing
library and its Actor consumers use ordinary Export/Apply/Preview together.

Once the library declaration is saved in the project, request its call nodes
through [CallTemplates](blueprint-workspace.md#create-reflected-native-call-nodes),
using the generated class's exact object path, for example
`/Game/Mods/Example/BFL_Types.BFL_FunctionLibrary_C::IsLarge` for the relocated
empty source above. Use `add-call` to insert the reflected node. The factory
reads the saved declaration, not unapplied source edits. A changed name or
signature requires corresponding edits in callers; include the library and
affected callers in the same Apply selection. Strict fresh-process comparison
still rejects unrepresented reconstruction changes.

The [optional argument contract](#optional-call-arguments) also applies to
supported scalar inputs on library calls. Defaults belong to the declaration;
an explicit equal value is applied but follows native reset semantics after
saving. This does not make Actor or
other object-reference inputs part of scalar argument inheritance.

`python -B -m tools.BlueprintText.tests.acceptance FunctionLibrary` exercises two Actor consumers, external Medium/Large
class references and their descendants, null/unrelated inputs, reflected call
insertion, joint function/input rename, changed optional defaults, fresh reopen,
AddSource and Preview. It cooks the library and consumers and independently
checks that editor BPT state is absent. This is editor execution and cooked
serialization evidence, not a test in the game.

### Component trees

Actor Blueprints support optional `componentClassOverrides`, an array of
`{"name":"ModuleComponent","class":"/Script/Game.CustomModuleComponent"}`.
Each entry replaces a direct constructor-created native ActorComponent with a
concrete native subclass of the inherited component class. Names are unique
(case-insensitive); the component must exist on the parent. Unreal's
`[Kismet] bAllowNativeComponentClassOverrides` must be enabled. BPT preserves
the native Blueprint declaration and applies it before compilation; it does
not patch the editor's native parent implementation or require BPT at runtime.
Omitting/removing an entry uses the inherited class. Keep the corresponding
`nativeDefaults.objects` classes, complete object inventory and property values
consistent with the chosen class, including typed object references in CDO
defaults. A class change can also change the subobject archetype used for delta
properties; retain constructor-initialized values against that new baseline.
Incompatible classes or incomplete state fail Apply rather than losing values.
Import a changed parent before a child; the existing batch contract requires
parent classes to exist outside the batch. The preview index lists authored
class substitutions and their before/after changes.

The `components` section contains `objects`, the `scs` root identity, and
`templates` / `generatedTemplates` reference lists. Each object declares `id`,
`name`, `class`, `outer`, `flags` and native-text `properties`. IDs are package-relative;
`$blueprint` and `$class` identify the owning Blueprint and generated class.
Edit properties directly; to add a component, provide its objects and update the
appropriate SCS/template references in the complete source. Objects are allocated
before their properties are imported, allowing cross-references. The codec rejects
duplicate IDs, unresolved/cyclic owners and invalid template references.
Runtime-created templates must be owned by stock `K2Node_AddComponent` nodes.
An ordinary `K2Node_CallFunction` calling `AddComponent` does not establish that
ownership: Unreal rebuilds the template list from stock nodes on editor load,
so later compilation can lose templates referenced only by generic calls.
Import rejects such unowned templates. Keep conditional creation in the graph;
moving a template into SCS would change when the component is created.
Simple direct-Actor assets can retain the legacy `root` section instead;
`root` and `components` are mutually exclusive. Component data is preserved by
the codec but is not a separate diagram in the graph viewer.

The separate `nativeDefaults.objects` tree preserves constructor-created native
default subobjects below the class default object (CDO), including nested objects.
Rows use the same identity/property fields as component objects; `$cdo` is the
root owner. Their property values are deltas against the actual inherited
subobject archetype, including native-constructor initialization and parent
Blueprint overrides, rather than against the component class CDO. Omitted
properties inherit that baseline; explicit zero/null overrides remain meaningful.

Import binds the existing constructor-created objects after compilation. Their
names, classes, owners, flags and complete inventory must match; this section
does not allocate or remove native components. Persistent CDO-owned objects
outside native-class default-subobject trees are rejected. Transient objects and
transient properties are outside this saved-state representation. An absent
section compares equal only to an empty tree; it never substitutes for omitted
nonempty state. Older pointer-only exports require a fresh export of the intact
asset through the [workspace workflow](blueprint-workspace.md#workspace-coordination).

Changed properties include their complete nested values, including zero-valued
fields. Saved component references marked DuplicateTransient are retained;
transient component properties are excluded. Export normalizes user-defined pin
default metadata using Unreal's save-time method. JSON pin names remain
case-sensitive, including in the Python entry point.

Use a prepared project containing the BlueprintText editor module and
the asset's dependencies. All actions below launch headless Unreal; warn first
and let the shared queue wait for the editor to become available. Project and
output paths must be below `Tmp/BlueprintText/`.

```powershell
$assetTool = './tools/BlueprintText/asset_text.py'
$projectFile = Join-Path $project 'BlueprintText.uproject'
$source = "$run/actor.json"
python -B $assetTool Export --project $projectFile --asset /Game/BP_Example --output $source
# Edit the source. Use a rebuild project with dependencies but no target asset.
# Keep the source asset identity; $rebuildProjectFile is that project's .uproject.
python -B $assetTool Import --project $rebuildProjectFile --input $source --output "$run/reopened.json"
```

Import refuses an existing target asset. It reconstructs, compiles and saves,
then exports in a fresh engine process and compares all represented fields.
Failure reports an adjacent evidence directory; inspect its logs and
`comparison.json`. A saved candidate can remain after a failed comparison.
Numeric property spellings are compared strictly. Entry order in each `node.pins`
object is also significant: native text preserves it, and nodes such as `Sequence`
use pin order for execution. Comparison reports a reordered pin list even when
all per-pin values match; do not sort these keys when formatting JSON. Key order
in other JSON objects is ignored. This check does not establish
runtime equivalence or preservation of state outside the supported envelope.
Export editor changes before the next text edit; there is no concurrent-edit
merge. Use the workspace workflow for transactional updates to existing assets.

The offline [codec](../asset_text_codec.py) converts schema-2
compact/native envelopes and creates call nodes from the engine catalogue:

```powershell
python -B tools/BlueprintText/asset_text_codec.py add-call $source --catalog tools/BlueprintText/.cache/catalog.json --operation /Script/Engine.KismetMathLibrary::Divide_DoubleDouble --id Division --graph Calculate --output "$run/edited.json"
```

Use an existing GraphGuid or unambiguous graph name. The command allocates IDs
and merges pin metadata;
edit the new node's `arguments` overrides and links in the resulting complete source.
`template` produces a standalone insertion fragment. `compact`, `native` and
`compare` perform offline conversion and comparison; use `--help` for arguments.
For native save acceptance, `compare` and `batch-compare` accept `--materialized`
to resolve omitted arguments against the fresh declaration snapshot. Import and
ImportBatch select it automatically. Comparing two pending JSON proposals uses
the default strict argument comparison.
New operations belong in shared discovery/serialization, not a per-mod builder.
For ordinary native functions beyond the initial math catalogue and supported
pure static Blueprint library functions, request
[workspace CallTemplates](blueprint-workspace.md#create-reflected-native-call-nodes)
and pass its returned catalogue to the same `add-call` command. Reflected pin
metadata supplies pure/exec structure, declaration defaults and reference requirements;
do not reconstruct those fields manually from a function's name or C++ signature.

### Optional call arguments

For function calls, **state the caller's requirements**. Do not enumerate or
compare callee defaults to choose the values to pass. A caller that needs a
maximum of 1000 passes 1000 even if the callee currently defaults to 1000;
a caller with no maximum requirement omits it. The tool accepts that omission
only if the declaration supplies a default. Simple Unreal arithmetic and logic
must show all operands explicitly under the [graph-writing rule](../../../docs/blueprint-graph-design-rule.md).
The presence of a node's `arguments` object opts that ordinary `call` into the
new contract. For example:

```json
"arguments": {
  "in:Name": "LargeContainerMaxWeightKg",
  "in:Default": "200.0",
  "in:Min": "1.0"
}
```

Here `GetFloat.Max` is omitted and uses its declared `FLT_MAX`. There is no
repeated upper-bound literal. `arguments: {}` requests declaration defaults for
unconnected inputs; it fails when any required argument is missing.
For each supported input, a wire supplies the expression; without a wire an
absent key uses the declaration default and a present string fixes an override.
`"0"`, `"false"`, `""`, and an explicit value equal to today's default are real
overrides. Wiring an input takes precedence over its retained disconnected value.
Delete its override key to return to inheritance; do not set it to today's
default as a substitute. Keep the complete pins and their engine metadata.

The initial boundary is ordinary Blueprint/native function calls with unsplit,
non-reference, non-container `int`, `int64`, `real` (float/double), `bool`, or
`string` input pins whose defaults Unreal does not mark ignored. The function's
default is used only when declared. Without one, a value or connection is
required: BPT does not supply an implicit zero, false or empty string by type.
Execution, target, output, reference, wildcard, enum, object/class, FText,
struct and container pins keep their existing representation and requirements.
Their defaults, when needed, remain in `defaults` or the typed pin fields.
Do not duplicate a governed input in both `arguments` and `defaults`.
Collapsed graph tunnel boundaries, events and macro definitions are not covered
by this argument contract. Calls *inside* a supported graph can use it.

New `template` and `add-call` results use this contract automatically. Reflected
native declaration defaults may be omitted by the factory; KismetMathLibrary
templates retain every literal operand explicitly for readable arithmetic and
logic. A template's operand is a starting value for the author to set according
to the required calculation, not a reason to rely on a native default. For an
existing ordinary call, use the offline explicit transition:

```powershell
python -B tools/BlueprintText/asset_text_codec.py use-arguments $source `
  --graph InitializeSettings --id ReadLargeCapacity --output "$work/edited.json"
```

The transition preserves every existing governed literal as an override.
Remove only keys that should follow the declaration (for example `in:Max`),
replace the workspace source with the complete edited document, then Apply.
Legacy calls without `arguments` keep their old literal semantics; deleting
one of their `defaults` entries is not a supported inheritance operation.
Older tools reject the new field rather than silently losing its meaning.

Function entry nodes can declare defaults with `parameterDefaults`, keyed by
their output parameter aliases. Its presence makes absent parameters required:

```json
"parameterDefaults": {
  "out:Default": "0.0",
  "out:Min": "-3.4028234663852886e38",
  "out:Max": "3.4028234663852886e38"
}
```

In this `GetFloat` declaration `Name` is required. An explicit `""` in this map
declares an empty-string default; absence means no default. Do not repeat these
governed parameter values in the entry's `defaults` or native user-pin metadata;
the codec materializes that engine representation. `use-parameter-defaults`,
with the same `--graph`, `--id`, `--output` interface as `use-arguments`, moves
nonempty old entry values into this map. The declaration's author then chooses
which defaults belong in its API, including any empty-string defaults. This is
declaration authoring, not a preliminary step for every caller. Existing
declarations without the map retain their nonempty native defaults; their
ambiguous empty defaults require an explicit declaration. Native C++ defaults
come from reflected declaration metadata, including explicitly empty defaults.

Apply resolves the current declaration, materializes pin values and saves ordinary
`UK2Node_CallFunction` nodes. The native import envelope's `callArguments` map
is exchange-only; no per-call override-intent fields or custom node class are
saved. Fresh export describes native state: a value matching its declared and
autogenerated default may be omitted again. Arithmetic operands remain explicit.

Explicit values equal to a default are applied, but their original author intent
is not retained separately. Unreal reconstruction/reset can replace such a value
when the declaration changes. If a future graph must retain a fixed value across
those changes, use a connected constant under the
[graph-design rule](../../../docs/blueprint-graph-design-rule.md). Do not add constants
to existing graphs merely to migrate them away from BPT nodes.

Fresh-process comparison checks effective requested values, links and represented
structure. Omitted values are resolved from the freshly reflected declaration,
not from the actual saved pin being checked. Derived declaration snapshots and
autogenerated defaults are not independent author input. Successful Apply
refreshes the temporary source from its checked export; recovery preserves later
author edits and rolls back its own snapshot refreshes. Edit `arguments` or the
callee's `parameterDefaults`, not `declarationDefaults`.

Changing a declaration updates defaulted callers when those callers are updated
and compiled. Include affected callers in the Apply selection; BPT never expands
its write set silently. This does not update already shipped bytecode or
independent imported library copies. Editor pin edits and resets have ordinary
Unreal semantics, with no BPT hooks required.

Cards show explicit arguments in the current snapshot; Details and
`--node ... --pin ...` expose the inherited default and declaration. A pending
explicit-equal override is visible until native save/export normalizes it.
Review marks a caller when a default it inherits changes; an unused default
change does not mark a wired or explicitly overridden input. Selected proposed
declarations resolve before Apply as a view-only operation.
Unavailable declarations retain their last exported snapshot; only Apply and
fresh engine validation establish the compiled result.

Saved nodes remain editable with ordinary Unreal Editor and the project's actual
dependencies. BPT tooling is needed only for exchange operations in the disposable
copy. Its `UncookedOnly` module is not part of the runtime payload.

### Collapsed graphs

Schema 2 supports ordinary K2 Collapsed Graph nodes (`K2Node_Composite`) with
entry/exit tunnels, including multiple nesting levels. Each child is a separate
entry in the asset's existing `graphs` array, with `kind: "collapsed"` and an
`owner` record:

```json
"owner": {
  "graph": "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
  "node": "K2Node_Composite_0",
  "entry": "K2Node_Tunnel_0",
  "exit": "K2Node_Tunnel_1"
}
```

`graph` is the parent's existing `properties.GraphGuid`; `node` names the
Composite in that parent, while `entry` and `exit` name tunnels in the child.
GraphGuid is the stable identity, including across renames. Preserve existing
GUIDs. Display names and node IDs are scoped: distinct owners may contain graphs
with the same short name. Root graphs omit `owner`. Flat documents retain their
existing shape, including after the last collapsed graph is removed.

The owner record is the sole representation of `BoundGraph`, `SubGraphs` and
reciprocal tunnel ownership pointers. Do not add those pointers to node or graph
properties. Node properties, user-pin metadata, pin identities, typed defaults
and links remain explicit. Links stay inside their graph; the boundary binds
matching native pin names/types with complementary directions. Export keeps the
parent immediately before its descendants, visiting each subtree before the
next sibling. Native serialization restores this order after reparenting while
preserving relative sibling order. Ownership, node payloads and pin order remain
explicit and are still checked by fresh-process comparison.

The codec rejects missing/multiple owners, cycles, duplicate graph identities,
missing tunnels, inconsistent pin boundaries and invalid local links before
Apply changes a package. Native reconstruction restores graph Outers and tunnel
references before compilation. Fresh-process comparison remains strict.
This is not macro-definition or arbitrary UObject-tree support.

Use [compact source reading](#read-graphs-without-unreal) to inspect this
hierarchy and reveal exact node or pin details as needed.

`python -B -m tools.BlueprintText.tests.acceptance NestedGraphs --output <new directory below Tmp/BlueprintText>`
runs the public workspace workflow in an isolated project through the shared
Unreal queue. It covers two levels, repeated names, a BPT body edit and rename,
strict re-export, invalid-owner rejection without changing the package, a no-op
Apply, and one-call Preview. Fresh-process Blueprint execution checks branch
results and side-effect order in UObject functions and Actor event/construction
graphs. Vector, array and object boundaries/defaults are checked structurally.
These are editor checks, not a cooked-game acceptance claim.

For mechanical extraction, use the workspace
[Collapse action](blueprint-workspace.md#extract-an-operation-into-a-collapsed-graph).
`python -B -m tools.BlueprintText.tests.acceptance CollapseGraphs --output <new directory below Tmp/BlueprintText>`
checks that public action in an isolated project, followed by strict Apply,
fresh-process result/side-effect assertions, no-op Apply and one-call Preview.
Its executable cases cover pure integer arithmetic, an assignment with a
continuation, terminal Actor paths and reparenting existing collapsed graphs.
Existing vector/array/object defaults remain part of the strict comparison;
this does not establish executable coverage for every new boundary type.
Offline transformation, rejection, identity and write-recovery checks run with
`python -B -m unittest tools.BlueprintText.tests.test_collapse_graphs`.

## Read graphs without Unreal

Read schema-2 source in layers: graph summaries, a compact selected graph,
then exact details only where the task needs them.

```powershell
python -B tools/BlueprintText/graph_hierarchy.py $source
python -B tools/BlueprintText/graph_hierarchy.py $source --graph $graphGuid
python -B tools/BlueprintText/graph_hierarchy.py $source --graph $graphGuid --node $nodeId
python -B tools/BlueprintText/graph_hierarchy.py $source --graph $graphGuid --node $nodeId --pin 'in:Value'
python -B tools/BlueprintText/graph_hierarchy.py $source --graph $graphGuid --view full
```

Take `$graphGuid` from the summary; an unambiguous graph name also works.
Node IDs are local to that graph. Use the exact pin alias shown in its `pins`
(including `in:` or `out:`); `in:Value` above is an example. Repeat `--node`
to inspect several nodes together. `--pin` requires exactly one node.
Unknown or ambiguous selections fail explicitly.

The default selected-graph view includes every node and link, original pin order,
operation identities, comments, relevant native properties and typed pins.
It preserves disabled nodes, terminal branches, reference/container semantics,
unknown properties and custom data. Ancestor operations and child summaries
retain the ownership context. It omits known editor layout, redundant GUIDs,
pin-template indirection and known inactive metadata. It does not fold flow,
infer reachability, resolve callbacks or simulate execution.

Explicit unconnected input values remain visible, including zero and empty strings;
inherited [optional arguments](#optional-call-arguments) are available in pin details.
connected, ignored and ordinary output defaults are not presented as runtime
values. Entry/tunnel `signatureDefaults` describe the declared signature.
Referenced own variables include their declaration and, when exported, their
`initialDefault`; that is an initial asset value, not a value at the current
execution point. External and local variables are not guessed from matching names.

`--node` returns exact source nodes, only their class/pin definitions, incident
links and typed neighboring endpoints. `--pin` narrows this to its exact source
record, full template, stored default and incident links. These details expose
fields omitted from the compact view. `--view full` returns the previous complete
selected-graph payload, including ancestor operations and required definitions.
Consumers of the old CLI detail shape must add `--view full`; the summary and
Python `inspect_graphs` API remain unchanged. Do not combine `--view full` with
node/pin selectors or `--context`.

All outputs are read-only views, not Apply input. Edit the complete workspace
source JSON. Reading does not change source files, launch Unreal, query missing
assets or establish runtime behavior.

### Reveal source context

Add `--context locals`, `--context components` or `--context all` to a selected
graph or node/pin view. This optional section does not expand the ordinary
compact output. For example, for a source with a settings function and a named
component template:

```powershell
python -B tools/BlueprintText/graph_hierarchy.py $source --graph ApplySettings --context locals
python -B tools/BlueprintText/graph_hierarchy.py $source --graph CreateIndicator --context components
python -B tools/BlueprintText/graph_hierarchy.py $source --component IndicatorTemplate
```

Local context follows collapsed ownership to the enclosing FunctionEntry and
matches referenced local variables by scope and GUID, or name when no GUID is
present. It returns the exact `LocalVariables(...)` source field, its parsed
declaration and the declaring graph/node. It never borrows a same-named variable
from another function. Missing or ambiguous declarations remain unresolved.
Declared defaults describe initialization, not values at the selected operation.

Component context recognizes named `AddComponent` uses of local templates.
`source-template` means the named template exists in this source; it does not
establish runtime target identity or creation success. Connected template names,
explicit template-context inputs and missing/ambiguous local templates remain
unresolved. It does not evaluate an inherited template or arbitrary component
lookup. Each resolved result contains the original object and its owned subtree;
property references are preserved without fetching referenced assets.

`--component` reads an exact object ID or an unambiguous object name from
`components.objects` or `nativeDefaults.objects`, including its owned subtree
and template-list membership or `native-default-subobject` role.
It is independent of graph selection and cannot be combined with graph/detail
selectors. Legacy `root` representations have no component-object registry.

### Find member uses

Search explicitly supplied schema-2 files. Use the workspace manifest to select
current exported editable sources; these snapshots also support read-only
analysis. Supply one version of each asset, rather than mixing snapshots.
For example:

```powershell
$sources = @('./Tmp/BlueprintText/example/blueprints/ModActor.json', './Tmp/BlueprintText/example/blueprints/Controller.json')
python -B tools/BlueprintText/graph_references.py @sources --variable FeatureEnabled --owner /Game/Mods/Example/ModActor
python -B tools/BlueprintText/graph_references.py @sources --function HandleControllerChanged
python -B tools/BlueprintText/graph_references.py $source --variable ActionAvailable --scope GetProvidedActionsBP
python -B tools/BlueprintText/graph_references.py $source --function CleanupDisabledFeature
```

Replace the example paths and member names with those from the selected source.
Choose exactly one `--function` or `--variable` with an exact member name.
`--owner` optionally limits the declared owner to an asset package or native
`/Script/Module.Class`; `--scope` limits local variables to an enclosing function
name. Results retain the asset, stable graph identity, full nested path, node
and source field. Disabled sites remain included and labelled.

Uses distinguish `direct-call`, variable `read`/`write`, `delegate-reference`
and `timer`. Delegate results identify directly connected bind/unbind/assign
nodes; storing or forwarding delegates is not traced. Named timers cover
`KismetSystemLibrary.K2_SetTimer` and `K2_SetTimerForNextTick`. Scheduling or
binding is not immediate callback execution and is never added as an execution
wire. Variable access means an explicit Get/Set node, not all indirect mutation
through references or native calls.

Source definitions resolve by owner and GUID, or name when no GUID is present,
using the same function-identity logic as preview navigation. A valid GUID can
locate a renamed definition; the result retains both source spelling and resolved
name. Missing source, unknown targets and ambiguous definitions are reported as
unresolved. `unresolvedCandidates` separately lists sites whose dynamic name or
unknown owner could not be matched to the query; these are not counted as uses.
No runtime subtype dispatch, arbitrary string invocation, recursive asset
discovery or missing native declaration is inferred. An empty search therefore
does not prove that a member is unused outside the stated coverage.

## Widget trees, interfaces and resources

`asset_text.py Export` reads ordinary uncooked Widget
Blueprints, their widget/slot object trees and animation-owned objects. The
`widget` section declares the `tree` object ID, `objects`, and optional `animations`
IDs. Objects retain their names, classes, owners, flags and native-text properties,
using the same object representation as component trees. `widget`, `components`
and the legacy `root` are mutually exclusive.

Implemented interfaces are exported as `interfaces` entries containing a `class`
path and owned `graphs` names; corresponding graphs use kind `interface`.
The offline compact/native codec preserves these sections and validates their
references. `Import` reconstructs these same widget and interface sections,
compiles/saves the Blueprint, and compares a fresh-process export with the source.
This verifies represented state; it does not establish runtime equivalence or general lossless
Blueprint support. Existing export exclusions still apply to macros, timelines,
extensions, unsupported nested object families and SCS inherited-component
overrides stored in nonempty `InheritableComponentHandler` records. An empty
handler created by the editor carries no override state and is accepted as
absence. This is distinct from supported native `componentClassOverrides`.

To add a widget or animation, declare its objects and hierarchy in the complete
source, then allocate its missing editor identity without changing existing GUIDs:

```powershell
python -B ./tools/BlueprintText/asset_text_codec.py register-widget `
  ./Tmp/BlueprintText/HUD-edited.json --id NewLabel `
  --output ./Tmp/BlueprintText/HUD-ready.json
```

`--id` is the declared widget/animation's `name`, not its full object ID. Repeating
registration for an existing name preserves its GUID. The importer rejects missing,
invalid or duplicated active widget identities; repair existing conflicts in the
source GUID map. Object owners, hierarchy references, reciprocal panel/slot links
and cycles are checked before Unreal traverses the widget tree. Animation objects
retain native property text; the shared importer handles Unreal's frame-range text
without weakening full-source comparison.

### Mutually referencing Blueprints

Use `ImportBatch` when Blueprints reference each other. Its input manifest
is `{"assets":["Actor.json","Operator.json","HUD.json"]}`; paths are resolved
relative to the manifest, and absolute source paths are also accepted.

```powershell
python -B tools/BlueprintText/asset_text.py `
  ImportBatch --project <prepared-project.uproject> `
  --input ./Tmp/BlueprintText/batch.json `
  --output ./Tmp/BlueprintText/batch-comparison.json
```

Every target asset must be absent and occur only once. The importer allocates all
Blueprint classes before populating their objects/graphs and compiling them as a
group. Parent classes must already exist outside the batch: rebuilding a parent
and its child together is explicitly rejected; import the parent first. Other
external dependencies, including textures and native class mirrors, must be
available in the project.

All members must compile and accept their defaults/templates before any package
is saved. The operation is not a filesystem transaction: save-time or I/O failures
can still leave partial output. Preserve the input and inspect the returned
evidence directory on failure. On success, the wrapper reopens all assets in a
fresh Unreal process and writes an overall/per-asset comparison report to
`--output`; reopened sources are retained in the evidence directory. Any represented-field
difference fails the operation. Import does not merge with existing assets.

### Preview resources

For HUD images, add `--preview-resources` to the same export invocation:

```powershell
python -B tools/BlueprintText/asset_text.py `
  Export --project <prepared-project.uproject> `
  --asset /Game/UI/HUD --output ./Tmp/BlueprintText/HUD.json `
  --preview-resources
```

This requires a Widget Blueprint. Warn before launching headless Unreal and use
a prepared project under `Tmp/BlueprintText/` with its dependencies.
The command reads asset data without saving the source assets. It writes compact
JSON plus `<output stem>.resources/manifest.json` and PNGs in one engine process;
no mod-specific source-image paths are used. Re-export after editor changes.
The PNG bundle is preview output; Blueprint import resolves the referenced texture
assets already present in the project and does not recreate textures from PNGs.

The resource manifest has `schema: 1`, `asset`, `engine`, a `textures` map keyed
by Unreal object path, and an `unsupported` list. Texture entries contain a PNG
`file` relative to the manifest and pixel `width`/`height`. Repeated brush references
share one image. Reflected brushes include nested styles and containers, but
external custom-widget/material object graphs are not expanded. Only ordinary
single-block, single-layer, single-slice Texture2D editor source images are exported.
Materials, render targets, named resources without a loaded asset, and textures
without readable source pixels are reported as unsupported with a reason. PNGs
represent source mip 0, not cooked compression or runtime material effects.

Unsupported resources do not fail the Blueprint export; inspect the manifest to
understand missing preview images. File-write and conversion failures do fail the
command and retain diagnostic evidence. Use only output from a successful run;
failed runs can leave partial files. Keep generated exports and images under `Tmp/`.

## Visual review without Unreal

### Browse a set of Blueprints

In Python use `tools.BlueprintText.render_preview_index.generate(manifest, output)`
with paths to the manifest and a new or empty output directory.

[render_preview_index.py](../render_preview_index.py)
generates all compact graphs, available widget previews, and a common HTML index
from one JSON manifest. It is offline and does not modify source exports:

Routine agent work uses the workspace's single `Preview` action, which owns
engine discovery and this rendering manifest. Use the lower-level renderer
directly only for an explicitly supplied set of exports or tool development.

```powershell
python -B tools/BlueprintText/render_preview_index.py `
  ./Tmp/BlueprintText/review/previews.json `
  --output ./Tmp/BlueprintText/review/site
```

Output must be a new or empty directory. Open its `index.html`. The directory
contains source snapshots, individual viewers and `summary.json`. On failure,
inspect the reported source/graph or resource diagnostic and use a new output
directory after correcting the input; a partial directory is not a finished preview.

The manifest accepts source paths or explicit records, in display order:

```json
{
  "title": "Blueprint previews",
  "description": "Exported editor assets",
  "assets": [
    "exports/Actor.json",
    {"source": "exports/Parent.json", "placeholder": true}
  ]
}
```

Paths are relative to the manifest. Package identity comes from each source;
duplicate identities are rejected. `placeholder: true` gives the card a yellow
background and a red italic warning. The tool does not infer placeholders from
names. Source `editorRole: "stub"` also supplies the marker. Optional `note` adds
plain text to a card.

Workspace-generated records also carry project `context`: asset identity,
class, role, selection, diagnostic reason, dependencies and referencers. A
record without source snapshots requires an explicit reason and unchanged
status. Such records and unselected stubs go into the compact inventory at the
bottom, not graph cards. A supported non-stub Blueprint can have a card even
when it is not selected for Apply but belongs to the selected work's forward
reference context. Workspace Preview excludes unrelated project assets; it is
not a project inventory. Both Before and proposed source references contribute
context, while reverse references alone do not expand it. Catalog dependency/referencer lists are not
displayed as editable functionality.

Asset references in editable source are displayed at their node/pin or named
Blueprint property, with exact paths in tooltips and links to preview entries
when available. Stub markers come from the supplied project context.
When an input literal contains one asset reference, its displayed value carries
the link, including inside a folded chain's own step; no duplicate reference
line is appended to the card. Typed object/class inputs (`DefaultObject`) appear
at the same input position with a readable object name; their exact reference
remains in the tooltip and Details. Review compares exact references even when
their displayed names match.
All graph presentations omit technical pin-type, member-owner and
implicit library-target links from cards. This includes duplicate type references
in user-defined pin declarations. These remain resolved in node Details
(`_typeReferences`); expanding graph structure does not add raw metadata labels.
Chosen asset values (including class defaults) retain their links in every view.
Viewer role/link metadata stays separate from BPT source. The summary distinguishes
`editableAssets`, `listedAssets` and displayed `graphs` from total `assets`.

With no changes, the index is a browser: no status badges, review legend or diff
explanations. Any `added`, `changed` or `removed` record enables review mode with
badges and colored borders. Use these record shapes:

- Added: `{"source":"after/New.json","status":"added"}`.
- Changed: `{"source":"after/Actor.json","before":"before/Actor.json","status":"changed"}`.
- Removed: `{"before":"before/Old.json","status":"removed"}`.
- Unchanged: a source path, or a record with `source` and optional
  `"status":"unchanged"`; do not supply `before`.

Changed snapshots must have the same asset identity. The batch renderer compares
stable node identities, represented fields (including resolved class and pin
definitions) and incident connections to derive node review marks automatically.
Both endpoints of a changed connection are marked. Node/link ordering and
equivalent type-table aliases do not count as edits. This compares represented
state, including technical fields, rather than proving behavioral equivalence.
Order inside each node's `pins` object is significant and marks the node and
graph as changed, even when pin values and connections are identical.
A changed record may also provide supplemental `reviews`, keyed by GraphGuid or
unambiguous graph name, using the existing [node review lists](#review-mode):
`"reviews":{"EventGraph":{"changed":["SetLimit"]}}`. Use actual exported node
IDs. Missing or incomplete lists do not suppress automatically detected changes.
Graph Before links appear only when the graph or its represented descendants
differ between snapshots, or the graph moves to another owner. A relocation
shows `Moved` with the previous full path in its tooltip; it does not by itself
mark the graph's contents as changed or enable **Show changes**. A graph moved
and edited shows both `Moved` and `Changed`. Changes to shared type-table aliases alone do not
make a graph different. Added and removed graphs show all their nodes marked
accordingly, including graphs removed from a changed Blueprint. Removed content
is rendered from the Before snapshot. `"demo":true` marks the index explicitly
as a fictional review. None of these annotations becomes Blueprint source state.

Collapsed graphs appear in an expandable tree with counts aligned at the right.
Their parent operation has a double border and shows the child name; a third
toolbar icon beside Details and Copy opens the child graph. The inner border
follows card resizing. The child page links back through ancestor
operations. Before navigation stays within the Before snapshot. Stable graph
identity keeps a rename from appearing as an unrelated deletion/addition.
When a represented child or descendant changes, the parent operation receives
a purple frame and a nested-change label; the child's page shows its own node
changes. Added and removed operations keep their own status without a
redundant nested-change label. Final-only view clears nested-change highlights.

Function calls also receive a double border and an open-graph icon when their
implementation is represented in the batch preview, including functions in other
Blueprints. Targets are resolved from BPT owner and member identity; absent or
ambiguous targets do not receive a guessed link. Removed calls use the Before
target; review batches also generate Before pages for unchanged callees so reverse
navigation stays in the same snapshot. Folded chains have no graph of their own,
so they have neither a header navigation button nor a double
border. Each represented function call inside a chain links from its numbered step.

The function or collapsed graph's entry node has a reverse-arrow control next to
Details and Copy for represented calling graphs. One caller opens directly;
multiple callers open a chooser beside the entry control, with full Blueprint
and nested graph paths. Repeated calls within one graph share one entry. A single
call site is highlighted on arrival, including when folded into an action chain.
Collapsed graphs use their owning graph as the caller. These links are derived
from the same BPT batch; no additional asset discovery or agent command is needed.
The chooser supports keyboard activation and Escape returns focus to its control.
Browser Back restores the saved view, filters, zoom and scroll position.

The preview root has **Find a node**, searching represented node IDs, display
names and graph paths without regard to case. Results show the Blueprint and
full nested path because IDs can repeat between graphs. Select a result to open
its graph and highlight the node, including a member of a folded card. A node
not represented in the current folded cards opens with grouping and expressions
off instead. **Include Before** adds old-snapshot results, including deleted
nodes. The query and snapshot choice survive Back
and are retained in the URL. Enter opens a unique result; with multiple matches,
it focuses the first result for selection. Search uses the same preview batch
and needs no extra agent command or asset query.

Each graph row shows local source node/link counts and a separate descendant
node count, independent of viewer folding. Deleted
graphs use Before counts. Review rows distinguish Added, Changed, Removed and
Nested changes; the last means the local graph is unchanged but a represented
descendant differs. Relocations additionally show Moved. Unchanged graphs have no badge,
and ordinary browse mode has no review badges. Widget previews
use the adjacent `.resources/manifest.json`; optional `resources` and
`beforeResources` override it for the corresponding snapshot. An empty widget
tree or missing resource manifest is explained in the index instead of creating
a misleading layout. Supplied widget resources use the same validation and
rendering limits as the [HUD preview](#hud-widget-preview). Stock layouts absent
from editor placeholders and runtime-created widgets are not reconstructed.

### View one graph

In Python call `tools.BlueprintText.render_graph.render(document, output, graph=name)`.
Pass the decoded document and a fresh HTML path. The optional `before` and
`review` arguments take decoded snapshots and marks. The result contains the
path, view, direction and graph counts.

```powershell
python -B tools/BlueprintText/render_graph.py './tools/BlueprintText/Examples/division.json' --output './Tmp/BlueprintText/division.html'
```

Requires Python 3.9+.
Use an `.html` output path. The self-contained viewer provides zoom,
independent **Group chains**, **Show expressions**, **Show unconnected** options
and top-to-bottom/left-to-right directions. Defaults are grouping on, expressions
and unconnected outputs off, direction TB. Use `--[no-]group-chains` and
`--[no-]expressions` for folding, `--graph` for graph selection and
`--direction TB|LR` for layout. Explicit folding options override
`--view simplified|full|expressions|combined` presets.
No model, network, engine, or catalogue call is involved. Input is never rewritten.

**Row width (nodes)** selects a target width of 1–12 standard cards (default 8)
in both directions. Changing it rearranges the current graph locally and fits
its width; the value is retained across option changes. Connected fragments
are laid out separately and packed into rows without splitting them. A fragment
can exceed the target width. The lower-level `render_graph.py` and
`render_preview_index.py` accept `--columns 8` to set the initial row width.

Primary execution chains align their execution ports, including when card sizes
or data ports differ. Secondary branches keep execution pin order. Linear pure
computations move together near their consumers without merging their cards;
shared values remain single nodes. Sources with one consumer are initially
ordered by that consumer's input ports, placing the input nearest execution
first. Data placement considers both producers and consumers, penalizes crossing
execution and other data connections, and revisits groups after their neighbors
are placed. Different ports on the same card still participate in crossing
checks; sharing a card does not imply sharing a connection point. This does not
force all data onto one side. Complex cycles and shared dependencies can still
produce wide layouts and crossing wires.
Execution links use straight segments and rounded bends. Routing considers
cards, the approaches to other ports, and already occupied tracks; unrelated
links must not share a run, whether or not they belong to a cycle. Crossings at
a point remain possible and do not mean a connection. Multiple links into the
same input pin may merge near that input, with a dot at the actual junction.
Different pins on the same node are never merged. The layout reserves approach
space for multiple incoming links and enough separation between execution ports;
links from a shared output diverge immediately. When a review shows old and
new actions from the same output, each link reserves its own departure lane.
Compact cards retain enough space between adjacent outputs for both versions.
Edges that close an execution cycle, including self-loops,
use separate exterior return lanes labelled `Loop back`; wrapping a forward
edge onto another row does not make it a cycle. Return links are excluded from
forward layer ordering, so an explicit loop does not flatten its body into a
single row sorted by node name. The return keeps its real source
and destination ports. The stock `StandardMacros:ForLoopWithBreak` is recognized
by its exact macro asset reference and execution pins: links into `Break` stop
the loop, so they do not collapse the body into one layer or receive a `Loop back`
label. The body follows execution order, with `LoopBody` before `Completed` in
port ordering. Each exit is labelled at its source (`else → Break`, for example)
and has a separate exterior rail. Junction dots mark the shared approach to the
real `Break` input; the layout reserves space for those approaches. The preview
does not invent an edge for the macro's implicit next iteration. A custom macro
is not assigned exit semantics merely because a pin is named `Break`.
Data links retain
ordinary curves and do not participate in obstacle avoidance; they can cross
cards. The browser recalculates routing after changing direction, row width or
visible output rows. Incoming and outgoing ports place
data left of execution in vertical views (above execution in horizontal views),
with stable pin order.
Links from the same pin share one endpoint; distinct pins keep separate points,
including after browser layout changes.

In HTML, click a node to highlight its incoming/outgoing links and immediate
neighbors; unrelated elements dim and link colours retain their meaning.
Click again, click the background, or press Escape to clear. Tab and Enter/Space
also select nodes. Changing folding options or direction clears selection. Only
displayed links participate; turn grouping and expressions off to expand internal links.

**Show unconnected** controls unconnected output descriptions on every node,
including execution branches, data types and output defaults, also inside folded
steps. It starts off and remains independent of grouping, formulas, direction
and review/final-only switching.
Connected outputs, input defaults and graph entry/exit signatures
remain visible. Unconnected advanced outputs are omitted when BPT declares
`AdvancedPinDisplay=Hidden`; connected advanced outputs remain visible, and
Details retains all source pins and defaults. Toggling **Show unconnected** resizes
cards and reroutes links in both directions. A selected node is centered with
the current zoom retained; without a selection the view resets and fits its width.

Custom event titles use the declared event name. Enhanced Input event titles
use the referenced action name, omitting the conventional `IA_` / `IAV_` prefix;
Details retains the exact name and reference. Both are colored as event entries.

Browser Back/Forward restores each graph visit's grouping and expression options,
direction, row width, unconnected-output filter, review mode, zoom, selected node
and scroll position.
The graph title shows the full nesting path: the Blueprint name links to the
preview index and ancestor graph names link to their respective pages.

**Show changes**, next to **Show unconnected**, requires both graph snapshots
and either review marks or nested implementation changes. Turn it off to render
the final graph with its own layout, without removed nodes, old links or change highlights.
The final-only choice follows graph links. Ordinary browse pages, empty review
mark lists and entirely added or removed graphs do not add this control. Entirely
added or removed graphs retain their status without a comparison toggle.

**Group chains** folds exclusive data chains and linear action chains into numbered
steps. It does not combine repeated computations or invent bypass connections.
Explicit Self nodes and their connections stay visible. Manually disabled nodes
stay separate and labelled `DISABLED`.

In schema 2, **Show editor nodes** reveals isolated automatic Unreal events
and their automatic parent calls in mixed graphs. The viewer checks Unreal's
ghost state (`Disabled` with no user-set enabled state) and connectivity.
It keeps nodes involved in edits or linked to authored work visible. Search
links reveal hidden targets. The viewer data and exported source retain every node.
The batch index groups unchanged starter-only or empty event graphs and
standard construction scripts with no local work under **Editor scaffolding**.
Opening a starter-only graph shows its nodes. A parent constructor call can
still execute.

An action with a connected data input stays separate, including when that input
comes from the preceding action. Unconnected defaults and technical Self target
inputs do not prevent folding; a target supplied by another object does.
Turning both folding options off displays every source node. Folded steps preserve
defaults, output connections and unconnected-output notes; data chains retain
their internal dependencies.
A sole unused execution output is treated as a terminal path; unused alternatives
remain visible.

**Show expressions** is an independent presentation option, not another editable
format. It folds recognized pure arithmetic, comparisons, boolean operations,
select, numeric conversions, predicates and supported Vector/container calls
into bounded formula cards. Native function identity and pin types
must match; unsupported operations and incomplete signatures stay as nodes.
Variable reads, shared results and graph boundaries remain separate. Operand
order, parentheses, select alternatives and numeric conversions are preserved;
the viewer does not evaluate or algebraically simplify formulas. Different review
statuses do not merge, and removed connections remain explicit. When both options
are on, formulas form first, then other eligible chains group; formula cards are
not folded again into chains. Turn both options off or use Details to inspect
the original nodes, pins and links; edit the BPT graph normally.

Supported predicates include object/class validity and comparisons, class
inheritance, name/byte comparisons, string equality/search/length/emptiness,
numeric-string and text-emptiness checks. `IsValid(object)` stays a named Unreal
check, not a replacement for `object != null`. String equality distinguishes
exact and case-insensitive matching; search flags remain labelled arguments.
Instance predicates (`IsPlayerControlled`, `HasAuthority`, `IsLocalController`,
actor/component tags and socket existence) retain the receiver, for example
`Self.IsPlayerControlled()` or `Target.ActorHasTag(Name("Enabled"))`.

Array/set/map count, emptiness and membership checks and array index validation
require concrete container element/key/value types. Numeric formulas also cover
integer arithmetic, clamp, abs, rounding, ranges and nearly-equal checks.
Scalar formulas additionally support `SafeDivide`, floating remainder, mixed
integer/float multiplication, `Fraction`, powers, square/root, sign, `lerp`,
`NormalizeToRange`, `MapRangeClamped`/`MapRangeUnclamped`, and
`FInterpTo`/`FInterpTo_Constant`. Named calls preserve Unreal behavior rather than
expanding a guessed identity: `SafeDivide(a, 0)` returns zero; `Sqrt` reports an
error and returns zero for a negative argument. Floating remainder is displayed
as `floatRemainder(a, b)`, not a language-dependent `%`; `Fraction` retains its
native identity. Range endpoint order, clamped/unclamped mode, delta time and
interpolation speed remain visible. A scalar lerp does not imply clamping alpha.
The supported trigonometric calls `Sin`, `Cos`, `DegTan`, and `DegAtan` display as
`sinRadians`, `cosRadians`, `tanDegrees`, and `atanDegrees`: the last returns
degrees, while the first three name their input angle unit.
Integer division/remainder retain named calls; enum-to-byte and float/double
conversions stay explicit. Tolerances and inclusive-range flags are never dropped.
Only supported explicit literals are rendered: missing operands, unresolved
asset/object literals, unknown signatures, mutable-reference inputs and
multi-output calls remain nodes. Random/time/search-for-object calls are not
expanded merely because Unreal marks them pure.

Vector formulas support `Vector(x, y, z)`, `dot(a, b)`, vector select,
addition/subtraction, vector-times-number multiplication, length, distance,
normalization, lerp and nearly-zero checks. `VInterpTo_Constant`
remains a named call with labelled current/target/time/speed arguments; its
interpolation algorithm is not expanded. Only the native `CoreUObject.Vector`
type is recognized for vector arithmetic, not arbitrary structs. Vector defaults require
three explicit numeric components; unsupported representations remain as nodes.
A `MakeVector` whose components are numeric defaults and have no incoming links
can be repeated as a literal in each consuming expression. Its source node and
links remain in Details. A consumer outside the supported expressions keeps the
constructor card; computed shared vectors are never duplicated this way.

Expression cards list typed inputs before `Output (type): formula`, separated by
a small vertical gap. Known names are retained; anonymous inputs use local
`value1`, `value2`, etc. in first-use order, reusing the name for repeated uses
and avoiding collisions with real names. Distinct same-name reads within one
formula receive local numeric suffixes; reads outside that formula do not
affect its input names. Formulas use monospace text, two-space
structural indentation and a target width of 60 characters. Long identifiers are
not split; cards widen as needed. Service labels use the ordinary bold label
font. Repeated uses of one source pin in one expression share a single arrow;
its tooltip lists all original destinations. Distinct source pins stay separate.
The mode works with review/final-only switching and browser history restoration.

Nodes describe operations and input values; function calls and variable getters
also show known output types. The header legend uses colored node cards and arrow
samples: blue entries/events, amber execution steps, grey data/other nodes;
solid amber execution links and dashed blue data links.
`Branch:` identifies execution outputs; `Output:` identifies data outputs.
Nodes without data outputs do not receive an extra placeholder label.
Unconnected text inputs show the stored source text from `DefaultTextValue`
(`NSLOCTEXT`, `LOCTEXT`, or `INVTEXT`), without resolving runtime translations.
Unknown text expressions remain visible verbatim; ignored defaults are omitted.
Details retains the complete original localization expression.
`Break Struct` names its declared structure and lists visible output fields as
`Field: name (type)`. Connected fields remain visible; unused fields follow
**Show unconnected**. These labels describe extracted fields, not stored values.
Collapsed graph tunnels are labelled `Graph Entry` and `Graph Exit` from their
declared direction. An exit Tunnel with no incoming execution link is shown as
an action labelled `Graph Never Continues` when it declares execution inputs or
the graph has an execution entry. This includes an exit with no pins. Review
uses the corresponding snapshot; removed links cannot imply a current continuation.
If the exit also declares data
results, the card warns that those results cannot be returned. This is a local
connection check, not whole-graph reachability analysis; pure data tunnels and
function returns keep their ordinary labels. Graph and function entries list visible data parameters as
`Parameter: name (type)`, including unused parameters. These are signatures,
not runtime values inferred from stored output defaults.
Graph exits and function results list their visible data results as
`Output: name (type)`, using their declared input pins. These signatures remain
visible with **Show unconnected** off. Input and output sections are separated
by a small gap. Folded chains instead separate successive steps, keeping each
step's inputs and outputs together without an internal gap. This grouping is
preserved when unconnected outputs are hidden. `Input`, `Output`, `Parameter`
and `Field` labels are bold.
Display titles split identifiers into readable words and wrap at word boundaries;
continued titles retain their heading style. Original identifiers remain in details.
Stored defaults on unconnected output pins are labelled `Output: name = value
(default; type)`, not presented as computed results. Connected or ignored output
defaults are omitted. The copy icon
copies the original node ID, or all IDs in a folded chain. The info icon opens
selectable source details below the node; the panel also offers copy controls.

Hover anywhere along an edge for `source node ID -> target node ID`, followed by
`From: pin (type)` and `To: pin (type)`. Each type comes from its own endpoint;
missing types are omitted, and folded steps resolve to their original endpoints.
Click for immediate selectable details. Every connected execution
output has a permanent label near its source; data labels stay in tooltips.
For Branch choices, `then` is left of `else` in vertical
view (above it in horizontal view). Unknown types are not guessed. These are
explicit graph links, not inferred timer callbacks or runtime behaviour.

The viewer accepts both compact schemas, including the earlier standalone
`nodes`/`links` shape; it does not render `.t3d`. There is no fixed node-count cap.
Traversal is iterative and selection uses a cached connection index. Python
prepares the four grouping and expression combinations once per snapshot,
sharing identical card templates. The browser lays out and routes only the
selected view and renders one inline SVG. Enable JavaScript to view the graph
offline. Generating and opening a preview requires no Node.js installation.

### Review mode

Workspace Preview and the batch renderer derive node marks automatically from
their snapshots. The lower-level single-graph renderer instead accepts the
current compact source, an original source and a JSON file of explicit node IDs
for the selected graph:

```json
{
  "added": ["NewDivision"],
  "changed": ["SetLimit"],
  "removed": ["OldConstant"]
}
```

```powershell
python -B tools/BlueprintText/render_graph.py ./Tmp/BlueprintText/review/after.json --before ./Tmp/BlueprintText/review/before.json --review ./Tmp/BlueprintText/review/review.json --graph EventGraph --output ./Tmp/BlueprintText/review/EventGraph.html
```

For this single-graph interface, the author supplies the lists; it does not
discover changes or verify that the lists are complete. For connection-only edits, mark both endpoint nodes as
changed. IDs must be unique across lists and match their declared state: added
exists in current (and must be absent from original when supplied), removed only
in original, changed in both. Original and
current must identify the same asset and graph. `--before` is required for
changed/removed nodes; it is optional for an additions-only review. Invalid marks
stop rendering with a diagnostic; correct the lists or selected source/graph.
Use fresh node identities when replacing a removed chain with a new call;
reusing a removed operation's ID represents it as Changed instead of Added.

Green `+`, purple `~` and red dashed `−` borders mark added, changed and removed
nodes; existing fill colours retain their execution/data meaning. Marked nodes
stay represented with folding enabled. Linear actions with the same review status may
fold under the ordinary dependency and branching rules; different statuses never
merge. Folded review details preserve every step's Before/After snapshots and
changed-field highlights. Marked data nodes remain separate. Removed nodes and
their original connections to displayed endpoints appear as translucent ghosts.
Changes remain a display overlay; neither
source is rewritten or imported into Unreal.

On changed nodes, modified description fields are purple; hover shows the
previous value. Comparison precedes text wrapping and matches named inputs and
outputs. Connection-only edits do not highlight unchanged description fields.
Only fields represented in the description can be highlighted there.

Details opens After by default (Before for a removed node), with a version
selector. Changed-node After marks individual fields by key, including nested
object headings; hover shows prior values. Added fields use `+`; removed fields
use `−` and strikethrough. GUID and position changes use neutral grey. Incident
links are compared by endpoint pair, ignoring order; other arrays are marked as
whole fields without an element diff. Before shows the original snapshot.
Reordered node pins mark the `pins` heading, whose tooltip lists the previous
order. After lists surviving pins in their current order, with removed pins
following them. Other object-key ordering does not count as a field change.
Copy contents returns clean JSON of the selected snapshot, without review
markers or deleted-field overlays. Keep review lists and generated previews with
temporary review output; they are not Blueprint source requirements.

### Function names

[Metadata/function-labels.json](../Metadata/function-labels.json)
is a versioned English snapshot of native Engine function display names and
compact titles. Lookup uses owner/function identity and native ancestry, with a
readable fallback for unknown functions. It covers loaded `/Script/Engine`
classes, not all plugin, game or Blueprint functions. This is UI metadata, not
the ignored insertion catalogue or a catalogue of every editor action.

To refresh after changing engines, run `asset_text.py
ExportLabels --project <prepared.uproject> --output <Tmp output>`,
then `python -B tools/BlueprintText/function_labels.py <export.json>
--output tools/BlueprintText/Metadata/function-labels.json`. The first
command launches Unreal; the second validates and deterministically publishes
the snapshot. Normal rendering reads the snapshot locally.

## HUD widget preview

[render_widget.py](../render_widget.py) builds
a standalone HTML preview from an existing widget-tree export and a PNG resource
bundle. It requires Python 3.9+ and does not launch Unreal, modify source assets,
or import review changes. First use the [widget export](#widget-trees-interfaces-and-resources)
command with `--preview-resources` to produce the compact source and images in one
headless Unreal invocation; rendering the resulting HTML is entirely offline.

```powershell
python -B tools/BlueprintText/render_widget.py `
  ./Tmp/BlueprintText/HUD.json `
  --output ./Tmp/BlueprintText/HUD.html
```

The default resource manifest is `HUD.resources/manifest.json` next to `HUD.json`.
Use `--resources <manifest.json>` to override it. The result reports the HTML path, widget/texture counts
and embedded font count with warnings. The HTML embeds its data, images and
[optional fonts](#local-hud-fonts). It needs no server or network.
After editor changes, regenerate the export and resource bundle, rebuild the HTML,
and reload it. The viewer does not watch assets or merge concurrent changes.

The exported tree's `RootWidget`, panel `Slots` and slot `Content` references
define the hierarchy. Object IDs retain the Blueprint name, for example
`HUD:WidgetTree.Root`; references can also use their full Unreal object paths.
Graphs and animations are not needed for layout rendering.

Use the resource manifest produced by the exporter for the same `asset`.
An empty texture map is valid. Missing referenced images and unsupported widgets
produce placeholders and warnings. Invalid references, cycles, duplicate object
IDs, a mismatched asset, invalid PNG dimensions or paths outside the resource
bundle fail rendering. Correct the reported input or regenerate its export before
retrying; do not substitute an unrelated resource bundle.

In the viewer:

- Select a widget in the hierarchy or canvas. Hierarchy checkboxes show/hide it;
  hiding a parent preserves its children's individual choices. Selection does
  not reveal hidden widgets. Exported `Hidden` widgets retain layout space but
  are not drawn, including their descendants. `Collapsed` widgets are excluded
  from layout. Reset visibility restores the exported states.
- Adjust image/text tint, widget opacity and sample text in the inspector.
  Multiline samples update approximate automatic sizing. Drag an element to
  move it; the gold corner handle moves the selected container and its children.
  Escape cancels a drag. Reset controls discard one widget's or all adjustments.
- **Copy review notes** copies widget IDs, original/requested values and movement
  deltas for the agent. If clipboard access is unavailable, the notes are selected
  for Ctrl+C. Tint values are linear RGBA converted from the browser's sRGB picker.
  Movement is recorded in preview layout units with its viewport and source slot;
  the agent must adapt it to the actual Unreal layout. Text samples are explicitly
  for layout review, not requests to replace dynamic text or bindings. Visibility
  checkboxes are viewing aids and are excluded from review notes.

Adjustments live only in the open page and disappear on reload. No modified asset
or compact source is saved. The review notes are a handoff for the agent, not an
automatically applicable patch.

The preview approximates CanvasPanel anchors/offsets/alignment, horizontal and
vertical boxes, InvalidationBox, ScaleBox, TextBlock, Image and RadialSlider.
Images use exported UV regions and tint. Font metrics, automatic sizing, box fill,
ScaleBox and radial rendering are approximate. Custom widgets are not expanded;
materials, transforms, non-default clipping, DPI rules, Blueprint bindings and
animations are not executed. This is a layout review aid, not a runtime HUD render
or proof of arbitrary widget support.

### Local HUD fonts

Workspace Export and Preview and single-asset Export with `--preview-resources`
automatically look up referenced TextBlock fonts in the installed game. The
editor can contain just a stub at the stock path. New resource manifests
record the selected faces, Steam build and available font bytes or a reason
for each missing face in the optional `fonts` array. An existing Before
snapshot keeps its original resources.

For each runtime Font, BPT selects the named entry in
`CompositeFont.DefaultTypeface.Fonts`, falling back to the primary entry.
It follows `LocalFontFaceAsset` by package and zero-based export index.
The [Voyage Tools reader](../../voyage_tools/docs/asset-inspection.md#read-a-cooked-font-face) reads
inline data or an accessible cooked `.ufont`. For a protected stock PAK,
the reader uses the user-maintained `Latest` folder by default.
BPT receives only the font bytes. Only single TTF or OTF faces with subface
index zero are supported.

By default, standalone rendering uses the saved bundle offline. Older PNG
bundles still work. To try the currently installed game for a previous export
without changing its files, run

```text
python -B tools/BlueprintText/render_widget.py Tmp/BlueprintText/HUD.json --game-fonts --output Tmp/BlueprintText/HUD.html
```

To use another key folder for one run, add `--key-folder Beta` to workspace
Export or Preview, single-asset Export with `--preview-resources`, or
`render_widget.py`. Supply one folder name only. In standalone rendering
this implies `--game-fonts`. The choice does not change the installed game,
mappings or workspace settings. Pass it again on the next run if needed.

For an explicit local override, set `BPT_FONT_ROOT` when producing new
resources or use `--font-root <directory>` instead of `--game-fonts` when
rendering. An explicit `--key-folder` takes precedence over `BPT_FONT_ROOT`
and cannot be combined with `--font-root`. Local overrides still use the
installed game to identify faces.
They take font bytes only from the supplied directory, which mirrors
the cooked inventory path of the FontFace package, with the export name as
the filename. For example, a face named `Digits` in `/Game/UI/Faces` uses
`Voyage/Content/UI/Digits.ufont`. A loose UE 5.8 `.ufont` contains a length-prefixed
font followed by optional geometry. A local `.ttf` or `.otf` with the same stem
can supply a substitute. The resolver ignores developer import paths and
downloads nothing. The Steam build identifies the lookup. It cannot establish
that local bytes match the shipped font.

Missing or rejected faces use a system font with a warning. A missing,
malformed or rejected key is reported in the widget page header and in
`fontWarnings` for workspace and single-asset exports and workspace Preview.
The standalone renderer includes details in `warnings`. The reader tries
only the chosen folder. Without reviewed mappings for the new
Steam build, BPT cannot resolve stock fonts for a new snapshot. Existing
bundles and HTML pages retain their embedded fonts in either case.
Select a TextBlock to see the face and source or fallback. Preview text changes
recalculate the auto-sized box and alignment. Browser measurement uses Slate's
96/72 point conversion and a stable baseline across digits and punctuation.
Glyph fallback, hinting, letter spacing, wrapping, outlines and game DPI scaling
can still differ from Slate.

**Keep generated manifests and HTML under Tmp.** They contain recoverable font
bytes. Do not commit them or put them in public artifacts.

## Checks

Source reading and scoped detail checks: `python -B -m unittest tools.BlueprintText.tests.test_graph_inspection`.
Member-use search and optional context checks: `python -B -m unittest tools.BlueprintText.tests.test_graph_references`.
Call-template request/factory checks: `python -B -m unittest tools.BlueprintText.tests.test_call_templates`.
Native reflection acceptance: `python -B -m tools.BlueprintText.tests.acceptance CallTemplates --output <new directory below Tmp/BlueprintText>`
with `--engine` for the selected engine. The isolated queued runner checks
reflection of the two String Table lookups used by Localize,
five component/math calls through strict Apply and fresh-process inspection,
explicit false overrides, pure pins, a connected const-reference input, rejected
missing-reference/latent cases, asset preservation after rejection and no-op Apply.
These are editor checks, not gameplay acceptance.
Offline renderer tests use Node.js on PATH to inspect the viewer's SVG.
Run `python -B -m unittest tools.BlueprintText.tests.test_render_graph` for presentation and
`python -B -m unittest tools.BlueprintText.tests.test_graph_routing` for execution order and loop classification.
Expression presentation and operation-boundary checks:
`python -B -m unittest discover -s tools/BlueprintText/tests -t . -p 'test*expression*.py'`.
Batch index checks: `python -B -m unittest tools.BlueprintText.tests.test_preview_index`.
Automatic structural comparison checks: `python -B -m unittest tools.BlueprintText.tests.test_graph_review`.
Function navigation checks: `python -B -m unittest tools.BlueprintText.tests.test_preview_graph_links`.
Review overlay checks: `python -B -m unittest tools.BlueprintText.tests.test_review_graph`.
Details comparison checks: `python -B -m unittest tools.BlueprintText.tests.test_review_details`.
Codec checks: `python -B -m unittest tools.BlueprintText.tests.test_asset_text_codec`.
Label checks: `python -B -m unittest tools.BlueprintText.tests.test_function_labels`.
HUD input/resource checks: `python -B -m unittest tools.BlueprintText.tests.test_render_widget`.
HUD font resolution and offline snapshots: `python -B -m unittest tools.BlueprintText.tests.test_widget_fonts`.
HUD interaction checks: `node tools/BlueprintText/tests/test_widget_viewer.js`
(synthetic DOM checks for visibility, tint/opacity/text, dragging, review copying
and source isolation; no Unreal or browser is launched).
With Node.js available, run `node tools/BlueprintText/tests/test_graph_interactions.js <division.html>`
on HTML rendered from the division example to check selection, details, copying and viewer controls
with a DOM stand-in (not a browser UI test).
Run `node tools/BlueprintText/tests/test_graph_layout.js <generated.html>`
to check fragment packing, execution alignment, adjustable width,
port ordering and compact cards in both directions on any
generated preview.
Run `node tools/BlueprintText/tests/test_graph_routing.js <generated.html>` to check
execution-wire/card clearance through independent path sampling, ordinary data
curves, hit paths, both directions, compact/expanded cards
and adjustable width.
The schema-1 engine acceptance runner is
`python -B -m tools.BlueprintText.tests.acceptance BlueprintText --output <new directory below Tmp/BlueprintText>`
with optional `--engine`. It builds an isolated project, checks compact and
native round trips, adds and removes nodes, preserves a headless simulated
editor change, exercises another asset and rejects selected unsupported state.
It also checks object/text pin defaults through native import/export and verifies
that compact export refuses them without changing the saved package. The whole
runner reserves the shared Unreal queue, including its expected-failure checks.
It writes `result.json` and logs in that directory. This is compilation and
serialization evidence, not GUI interaction, cooking, game behaviour, or a
token-cost measurement. Schema-2 imports perform their own fresh-process
round-trip comparison; they are not covered by the schema-1 acceptance runner.

For schema-2 engine acceptance, use the generic fixture runner on a disposable
prepared project and existing compact sources:

```powershell
python -B -m tools.BlueprintText.tests.test_asset_text_roundtrip `
  --project ./Tmp/BlueprintText/demo/Project/BlueprintText.uproject `
  --input ./Tmp/BlueprintText/batch.json `
  --output ./Tmp/BlueprintText/acceptance-new
```

Warn before running it: it invokes the queued public importer and a fresh-process
re-export. Let the queue wait for open editors; do not close them without
authorization. Python 3.11+ and the configured
Unreal engine are required. The project and a new output directory must be below
`Tmp/BlueprintText/`. The project must already contain all external
dependencies and the current BlueprintText module. The runner temporarily moves only
the target `.uasset` files, retains rebuilt candidates and logs, then restores
originals and checks their bytes even after an import failure. It accepts ordinary
uncooked Blueprint packages without `.uexp`/`.ubulk` sidecars. Never use it on a
production project.

Use `--single` with one compact source instead of a batch manifest. For a negative
case, `--expect-error "diagnostic text"` requires a nonzero result, the named
diagnostic and no saved candidate. `--keep-existing` is restricted to negative
cases testing refusal to overwrite a target. A successful result is reported in
`result.json`. On failure inspect `worker.log` and the import operation's engine/comparison
evidence. These checks validate serialization and compilation, not gameplay.
