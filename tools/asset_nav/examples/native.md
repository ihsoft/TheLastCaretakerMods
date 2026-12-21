# Reflection and native callbacks

[AssetNav query index](../AGENTS.md)

## When a Blueprint search returns no bindings

**Zero Blueprint matches leave native subscriptions unknown.** A private
reflected callback can exist without a serialized Blueprint caller or
binding. Check [registered functions](#reflected-classes-and-functions)
for its owner, flags and signature. Then check [native calls and subscriptions](#native-calls-and-subscriptions).
A declaration alone cannot establish that a live instance receives notifications.

## Reflected classes and functions

Use these queries even when the Blueprint has no visible call site.

```powershell
python -m tools.asset_nav method PlayerInventoryChanged
python -m tools.asset_nav methods BP_VoyageTaskListWidget --name PlayerInventoryChanged
python -m tools.asset_nav lineage BP_VoyageTaskListWidget
python -m tools.asset_nav fields BP_VoyageHUD --name GameStateTopWidgets
python -m tools.asset_nav fields BP_PlayingWidget --name TaskListWidget
```

- `method` finds an exact function name across owners. In the
  [HUD example](widgets.md#instance-access-paths),
  `UVoyageBaseBadgeWidget` takes an `InPlayerState` argument. The registration
  on `UVoyageTaskListWidget` is private, native, returns `void`, takes no
  arguments and lacks `BlueprintCallable`. Check the stock flags even when
  [editor declarations](../../../mods/MoreMacros/BUILD.md#editor-declarations)
  expose more access.
- `lineage` follows exported Blueprint parents, then the USMAP hierarchy.
  Supply a full Blueprint package, unique leaf or generated class name,
  USMAP class name or registered C++ class name. Check `stoppedAt`. A
  generated class needs a unique export name and matching USMAP parent to
  contribute local declarations. When `mapped` is false, known ancestors
  can still supply declarations.
- `fields` and `methods` list declarations on the selected class and its
  ancestors, nearest first. Use `--local` for just the selected class,
  `--name` for an exact case-insensitive member name and `--limit` to
  change the default of 20 results. Private declarations on a base class
  retain their original access.
- `fields` reports USMAP types and serialization slots. For example,
  `VoyageHUD` declares `GameStateTopWidgets` as `Map<Name, Object>`.
  When the shipping registration also identifies the target,
  `valueKind` distinguishes a class from an object and `valueClass`
  supplies its type constraint. For maps these describe the value.
  [Property queries](assets.md#stock-asset-properties) can return no serialized
  value for this field. Neither query shows the contents of a live map.
- `methods` reads reflected functions from the shipping image. Use
  [`functions`](blueprints.md#blueprint-logic) for Blueprint scripts. The `native` flag
  is independent of registration. `dataSectionOffset` identifies the
  registration record relative to the start of `.data`. It gives no
  location for the function body.

Read `signature` before relying on parameters. `decoded` reports Unreal
property types and flags. For example, `out` records `CPF_OutParm` and may
also appear on a const reference. Exact C++ spelling can differ. `partial`
keeps available details when a type target is unknown (`?`) or a delegate
or field path lacks a full description. `unavailable` provides a reason.
An unknown signature gives no evidence about the number of arguments.

Check `reflection` for sources, counts and signature coverage. The Win64 UE 5.8
reader requires a mapped owner and matching class link and function registration.
`unmatchedLinks` counts gaps among the links recognized on those owners.
Unreflected C++ functions and unsupported layouts can escape the index.
With `mapping-only` status, `lineage` and `fields` remain available. Function
queries report the diagnostic. Continue with [focused inspection](../../native_access/docs/executable-inspection.md)
when coverage is insufficient.

## Function usage by owner

Use `function-usage CLASS FUNCTION` before choosing a function to call from an
asset. In MCP use `function_usage` with `class_or_package` and `function`.

```powershell
python -m tools.asset_nav function-usage VoyageAnchorComponent DropAnchor
python -m tools.asset_nav function-usage BP_VoyageTaskListWidget PlayerInventoryChanged --project MoreMacros
python -m tools.asset_nav function-usage VoyageTaskListWidget PlayerTaskChanged
python -m tools.asset_nav function-usage BP_FillTasks ExecuteMacro --project MoreMacros
```

- On Steam build 27464364, `DropAnchor` has four `blueprintCallers` sites and
  one direct native call from `VoyageModuleAnchor.OnPersistentActorPostLoad`
  under `native.callers`. Its `native.writes` includes a store of true to
  `AnchorDropped`. Check conditions before inferring what happens on load.
  Query `function-usage BP_Module_Anchor OnPersistentActorPostLoad` and
  check `sameNameDeclarations`. The native `VoyageModuleAnchor` and this
  Blueprint each derive from `VoyageModuleActor`. They have separate
  implementations. The reverse lookup on `VoyageModuleAnchor` lists
  100 `sameNameBlueprints` on that build. Use `--limit 100` to see them all.
- The saved MoreMacros project adds a call from `BP_FillTasks.ExecuteMacro`
  to the private task list callback. Check `declarations` for the inherited
  signature and flags. The badge widget in `sameNameDeclarations` takes a
  different argument. A serialized call alone cannot establish that a live
  instance exists or that another mod can invoke the function. Follow the
  [asset-mod rules](../../../docs/research-workflow-rule.md#native-behavior-in-asset-mods).
- Follow `native.calls` to `PlayerTaskChanged` and look back at its
  `native.callers` to verify the edge. Only direct calls between uniquely
  identified targets are matched. Check `dispatch`, `fieldScan` and `scans`.
  A null group means coverage is unavailable. Empty results leave indirect
  calls and unscanned code open. For registrations of the callback itself,
  use `native-sites`. The `delegateOperations` group covers operations inside
  the selected body.
- A Blueprint implementation takes precedence. Its `blueprint` section
  keeps the selected receiver, parameters and direct operations separate
  from any registered base declaration. Query the base explicitly to inspect
  its body. Check `skippedCallers`, script `state` and `gaps`. For
  `ExecuteUbergraph_*`, `--entry OFFSET` selects both incoming calls and
  reachable statements for that event. Follow [effects](values.md) for
  changes through Blueprint helpers.

Each result group has its own [result limit](../maintenance.md#result-limits).
For `ambiguous` or
`no-declaration`, inspect the lineage and narrow the owner. `observedCalls`
preserves explicit script references when a registration is missing.
Use `callers FUNCTION` for a broader search including unresolved names.

## Field usage by owner

Use `field-usage CLASS FIELD` when a value changes unexpectedly or the
same name occurs on several classes. In MCP call `field_usage` with
`class_or_package`, `field` and optionally `limit`.

```powershell
python -m tools.asset_nav field-usage VoyageAnchorComponent AnchorDropped
python -m tools.asset_nav field-usage VoyageModuleAnchor AnchorDropped
python -m tools.asset_nav field-usage BP_Module_Anchor AnchorDropped
```

These queries select three separate declarations. Compare the following
evidence before choosing an asset or a reflected method.

- On the component, `native.writes` shows `DropAnchor` storing true and
  `LiftAnchor` storing false. `native.writerCallers` includes direct calls
  from `BP_AnchorButton` and `BP_Module_Anchor`. A call site alone cannot
  establish that the method reached the store.
- `VoyageModuleAnchor.OnAnchorDropped` and `OnAnchorLifted` read the
  component field through an object reference and write their own field.
  Check `source` on each instruction. These accesses alone do not establish
  the value transferred between the fields.
- The Blueprint's own `AnchorDropped` has a direct assignment under
  `blueprint.writes`. A name-only `writes AnchorDropped` search can return
  this assignment even when investigating the component.

### Coverage and identity

- `resolved` selects one declaration from the class hierarchy. The results
  cover that declaration across the selected packages and indexed game code.
  `sameNameDeclarations` lists other USMAP declarations. For mods without
  a stock schema, `observed` reports bytecode references to an exact generated
  class export, without assuming a type. `ambiguous` and `no-declaration`
  leave the field unselected. Inspect the lineage and narrow the owner.
- `blueprint.reads` and `blueprint.writes` cover instance variables.
  Sites missing owner evidence stay under `blueprint.unresolved`.
  Use [name searches](blueprints.md#blueprint-logic) for struct members,
  [effects](values.md#blueprint-values-and-effects-across-calls) for indirect
  changes and [get](widgets.md#check-nested-widget-overrides) for saved values.
- Check `native.status` independently. A missing layout or unavailable
  native index leaves Blueprint evidence usable. Writer callers require a
  direct script reference matching the writer class and method. Dynamic
  calls can be missed. The search uses all writers before limiting each
  list independently. Check each list's `total` and `truncated`.

## Native field accesses

Use `native-field` alongside [Blueprint reads and writes](blueprints.md#blueprint-logic)
before changing a serialized default or concluding that a property is unused.
The MCP tool is `native_field` with arguments `class_or_package`, `field`
and optional `access` and `limit`.

```powershell
python -m tools.asset_nav native-field BP_VoyageTaskListWidget bShowAllTasks --access read
python -m tools.asset_nav native-field VoyageBaseInventoryComponent PrimaryIconIndex --access write
python -m tools.asset_nav native VoyageBaseInventoryComponent SetIconPalette
python -m tools.asset_nav native-field VoyageAnchorComponent AnchorDropped
```

- The task list inherits `bShowAllTasks`. Both `PlayerTaskAdded` and
  `PlayerTaskChanged` read it. Check the [owning widget instance](widgets.md#check-nested-widget-overrides)
  to establish which value an asset supplies.
- `SetPrimaryIconIndex` and `SetIconPalette` both write `PrimaryIconIndex`.
  The latter contains alternative stores including a zero. Check branches
  before assuming which value survives. The reverse query under
  `results[].fieldAccesses` lists direct operations in that method.
- `DropAnchor` and `LiftAnchor` each read and write `AnchorDropped`. Their
  reflected declarations are candidates for further investigation. Verify
  the receiver, arguments and side effects under the [asset mod rules](../../../docs/research-workflow-rule.md#native-behavior-in-asset-mods).

### Interpret the matches

The class or Blueprint selects a field declaration through its ancestry.
Results cover that declaration across indexed methods, including derived
classes. They cannot identify a live instance. `status` distinguishes
`no-declaration`, `ambiguous`, `no-layout` and `indexed`. Even an indexed
field with zero matches can be used. Continue with focused inspection.

Each result identifies the instruction, its build-relative `siteRva`, the
`partRva` of the wrapper (`thunk`) or implementation candidate (`target`),
and the typed `source`. The source can be the instance, an object parameter
or one direct object field loaded from either. `field.byteOffset` comes from
native registration. A USMAP slot is a separate serialization index.
For packed booleans, `bitMask` selects the bit within the reported byte.
Only an unambiguous bit operation qualifies. `read-write` matches either
filter. Counts refer to instructions, including mutually exclusive paths.
For unambiguous constant boolean stores, `writtenValue` reports the value
at that instruction. Its absence leaves the stored value unknown.

Check `results[].dispatch.fieldScan` in `native` before interpreting an empty
list. Missing dispatch, shared code, incomplete ranges, unsupported control
flow or an uncertain argument layout can leave gaps. A scanned range still
has limits. The index recognizes selected direct operations on scalar, enum,
boolean and object fields. Address formation alone, accesses through
unresolved pointers, most aggregate data, helper side effects and unreflected
functions remain outside this search. A native write gives evidence about
game behavior. It grants no asset-level write access.

## Event usage by owner

Use `event-usage CLASS EVENT` for a multicast delegate. Choose the class that
exposes the event, which can differ from the class receiving the callback.
In MCP use `event_usage` with `class_or_package` and `event`.

```powershell
python -m tools.asset_nav event-usage VoyageModuleComponent OnModulePowerStateChanged --project BuildableLazarusRack --limit 1
python -m tools.asset_nav event-usage VoyageBaseInventoryComponent OnInventoryChanged
```

- For the chamber, compare `blueprint.subscribe` and `blueprint.unsubscribe`.
  Both show `HandleChamberPower` even with one row per group. Sites in selected
  projects or cooked mods come first. Compare `selectedTotal` with `total`
  to see how much comes from those packages. Add `--package BP_LazarusSeedChamber`
  to restrict Blueprint sites while retaining native operations.
- For the HUD, check `native.subscribe` for `PlayerInventoryChanged`.
  Compare `source.argument` with the vault callback and `immediateCall.owner`
  with the class you intend to refresh. Follow [function usage](#function-usage-by-owner)
  on that owner. A matching event and callback name alone cannot identify
  the inventory or prove delivery.

### Interpret event evidence

- Check `status` and `sameNameDeclarations`. An unmapped Blueprint can yield
  `observed` from an exact class export reference. For `no-declaration`,
  `ambiguous` or `not-multicast`, check the owner and try `bindings NAME`.
- Check `blueprint.clear` for bulk removals and `blueprint.broadcast` for
  sends. When a handler is passed through helpers, read
  [propagation.routes](blueprints.md#blueprint-delegate-arguments). The default
  depth is four calls. Use `--depth 0` for local handlers only.
- `componentBindings` follows a named component property through its
  registered object type to the event declaration. `unresolved` keeps
  uncertain matches separate. Creating a delegate with a matching handler
  name alone does not count as subscribing.
- `native.subscribe` and `native.unsubscribe` require a resolved event owner.
  Read `callbackMatch` separately for receiver evidence and `functionContexts`
  for [enclosing methods](#find-the-enclosing-method). Keep `candidates` and
  `counterpartHints` separate from resolved sites. See [native evidence](#read-the-evidence).
  Each group has its own result limit. Counts describe static sites. Neither
  their difference nor an empty group establishes a live subscription.

## Native calls and subscriptions

Use `native` with a class or Blueprint package and an exact method name.
Use `native-sites` to search all owners by callback name. Add `--event`
to search resolved event fields. Use `--candidate-event` separately to
investigate tentative matches. These queries read SQLite.

```powershell
python -m tools.asset_nav native BP_VoyageTaskListWidget PlayerInventoryChanged
python -m tools.asset_nav native-sites PlayerInventoryChanged
python -m tools.asset_nav native-sites OnInventoryChanged --event
python -m tools.asset_nav native-sites OnInventoryChanged --candidate-event
python -m tools.asset_nav native-sites PlayerTaskAdded --event
python -m tools.asset_nav native-sites OnProgress
python -m tools.asset_nav native-sites BuildUI
python -m tools.asset_nav native-sites OnInventoryRemove
```

In the HUD example, `PlayerInventoryChanged` has direct call matches for
`GetTasks`, `PlayerTaskChanged` and `PlayerRepairTaskChanged`. The binding
site checks the result of `GetInventory(PlayerInventory)`. A null result
skips both the add and the immediate call on that path. The event search
also finds a separate callback for `GetInventory(PlayerVault)`. Always
check the source argument before choosing the inventory to investigate.
For `PlayerTaskAdded`, the earlier `GetTotalNumTasks` call on the same
object identifies `VoyagePlayerState` as the source type. Several task
events share this source in the same function.

## Find the enclosing method

To investigate how the HUD changes fabrication sources, follow one callback
to its registration code and inspect the other delegate operations there.

```powershell
python -m tools.asset_nav native-sites OnFabricationEvent --limit 40
python -m tools.asset_nav native VoyageHudCraftQueueWidget SetFabricator
```

1. For each returned `delegateSites` row, look up its `functionRva` in
   `functionContexts`. A `unique-target` matches the start of the enclosing
   range to one indexed reflected dispatch target. Check its `declaration`.
   A `shared-target` has multiple wrappers. An `unmatched` range has no
   usable match. Both leave the enclosing method unidentified.
2. For the group matching `VoyageHudCraftQueueWidget.SetFabricator`,
   the declaration gives the `InFabricator` parameter of type
   `Object<VoyageFabricatorComponent>`. The second query returns that
   declaration in `results[]`. Check the stock flags and find a live widget
   before considering a call from an asset.
3. Each method's `containedSites.results` lists operations within that
   target, including callbacks named `OnQueueChanged` and `OnProgress`.
   Check `total` and `truncated`. A null `containedSites` means no unique
   scannable target. The top-level `delegateSites` and `totalSites` still
   concern callbacks named like the query method itself.

The enclosing method can register a callback on behalf of another object.
Its parameters alone cannot identify the event source, distinguish old and
new component instances, or prove which branches run. Check each site's
own evidence separately. Follow the [asset mod rules](../../../docs/research-workflow-rule.md#native-behavior-in-asset-mods)
when deciding whether a reflected method is useful to the mod.

## Trace the event source

Compare the operations in `results[].containedSites.results` for these setters.

```powershell
python -m tools.asset_nav native VoyageHudCraftQueueWidget SetFabricator
python -m tools.asset_nav native VoyageInventoryWidget SetInventorySource
python -m tools.asset_nav native-sites StartFabricationDelegate --event
```

- In `SetFabricator`, the additions use the `InFabricator` parameter.
  For example, `StartFabricationDelegate` targets `OnFabricationEvent`.
  The removals use a weak lookup on the widget. Compare
  `weakReference.callRva` and `receiverFieldOffset`. A common lookup
  and matching delegate offsets alone cannot establish the stored object's
  class or justify copying event names from the additions.
- In `SetInventorySource`, follow `source.base` to the widget and
  `source.field` to its weak `SourceInventory` field. The declared field
  type identifies several events. For `OnInventoryMaxWeightLimitChanged`,
  the callback name and field type still leave the event unresolved.
  Check the site's `event` before treating a name as an event.

The source of the delegate and the object receiving the callback can differ.
Use the source to locate relevant assets and reflected methods. A native
field offset alone supplies no Blueprint access path.

## Read the evidence

- `dispatch.thunkRva` identifies the Unreal dispatch wrapper. A recognized
  direct call or jump after argument processing supplies a candidate
  `targetRva`. A wrapper can contain inlined logic or indirect dispatch.
  A missing target leaves the implementation unresolved.
- `callMatches` identifies direct calls in the target's code range whose
  destination matches a single indexed wrapper transfer. Inlining, shared
  compiler helpers and unrecognized wrappers limit attribution. Check
  `scan`, `directCalls` and `indirectCalls`. Even a complete range can
  contain mutually exclusive branches. These matches do not establish
  execution order, reachability or every effect.
- `delegateSites` lists recognized attempts to add a callback unless already
  present (`addUnique`) or remove a matching pair (`remove`). `name-only`
  can belong to another class, including in a class-scoped query.
  `same-receiver-call` means an immediate direct call matches the callback
  on the same receiver register. The call is separate from event delivery.
- `form` distinguishes a direct helper call from an inline removal. For
  the latter, `comparisonRva` locates the receiver lookup and `siteRva`
  locates the count decrement on the matched path. A search for a pair
  alone cannot establish removal.
- `source.kind` can identify a returned object (`return`), a prior call on
  the same object (`receiver`), the enclosing method's instance (`instance`),
  an object argument (`parameter`) or a reflected object field (`field`).
  For a field, inspect `base`, `fieldOwner`, `fieldKind` and `fieldType`.
  `eventOwner` declares the matching multicast field, which may be inherited.
  Only rely on a local null check when `condition` is present.
- Entry arguments require a unique reflected target and a supported Win64
  signature. The analysis follows register copies, short stack spills and
  matching origins across branches within one function. Conflicting inputs,
  unsupported instructions and calls that can overwrite a value limit the
  trace. The actual argument at the caller and live object identity remain open.
- `eventCandidate` uses a possible callback owner's object field and that
  field's declared type to interpret the two member offsets. The assumed
  receiver class still needs independent verification. These results are
  excluded from `--event`. Neither search covers sites whose event remains
  unknown. Try the callback name and inspect the source when in doubt.
- `weakReference` records a recognized weak pointer lookup. Its optional
  `receiverFieldOffset` identifies the field address passed to the lookup.
  A weak field identified only through a possible callback owner can
  supply an `eventCandidate` with `fieldKind: WeakObject`. A field traced
  to a typed method input can supply a `source` directly.
- `counterpartHint` links a possible add/remove pair by `siteRva`. It
  requires one indexed native callback owner, one add and one removal at
  the same member offset, and no conflicting local evidence. Its nested
  `event` belongs to the **other** site. For example, the removal for
  `OnInventoryRemove` points to an add with a known event. This link
  cannot establish that both operations use the same inventory instance.
  Neither event filter uses the hint.
- `--limit` bounds each list independently, default 20.
- RVAs are relative to this build's image base. For a specific instruction
  question use [executable inspection](../../native_access/docs/executable-inspection.md) on the
  same build. The declaration's `dataSectionOffset` uses a different origin.

**Active subscriptions remain unknown.** These patterns cover a subset of
Win64 UE 5.8 code generation. In particular, removals, bulk cleanup, sparse
delegates and indirect calls can be missed. Zero matches leave native
behavior open. Check focused evidence and, when needed, the live instance.
