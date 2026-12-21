# Stock HUD message cards

Voyage's stock message list can display temporary text from a mod Blueprint,
including development diagnostics, without changing inventory, replacing the
HUD, overriding stock assets or shipping a native DLL. Reflection and stock
Blueprint inspection on Steam build `25982825` establish the interface below;
in-game observation confirms arbitrary text cards and their expiry, including
a 20-second lifetime. This build identifies the evidence, not an applicability
requirement. Recheck affected contracts when current evidence disagrees.

## Sending a text card

Use the live `VoyagePlayerController` and its callable
`AddMessageBySlot(MessageContent, int32 Slot, float ThrottleTime) -> bool`.
For a new loot-style card, read `LootMessageListIndex` for the slot and
`LootMessageSubClass` for the content's widget class. Updating an existing
card requires its original list and key. The inspected stock
`BP_VoyagePlayerController` selects `BP_LootMessage_C` and has
`LootMessageDuration = 4.0`. A caller can supply a different duration.

For a plain text card, populate these members of `/Script/Voyage.MessageContent`:

| Member | Value and purpose |
| --- | --- |
| `UniqueContentKey` | Nonempty `FString` identifying the message; use a mod-prefixed key to avoid collisions with other callers. |
| `Header`, `Body` | `FText` containing the title and details. |
| `duration`, `Delay` | Float lifetime and delay; an immediate card uses `Delay = 0`. |
| `bShowImage` | `false` for text-only content. |
| `SubClass` | The controller's live `LootMessageSubClass`. |

`BP_LootMessage` contains header and body text widgets, but no footer widget.
Setting `MessageContent.Footer` therefore does not supply another visible line
in this layout. Put details in `Body` and keep them short: the observed layout
fits a header and two body lines; five body lines overflowed its background.
Text length, wrapping and screen layout still need visual acceptance for the
intended content. This mechanism does not imply that persistent diagnostics
belong in a released mod.

## Acceptance, readiness and throttling

The native call rejects an empty key. It returns false when the HUD, game widget
or requested message-list widget is unavailable, and does not queue delivery.
A true result means that the list returned a message widget; it does not prove
that all text fits or that the player read it.

With `ThrottleTime > 0`, throttling is keyed by `UniqueContentKey`. The native
path records an accepted attempt's timestamp **before** checking HUD readiness.
An early failed attempt can consequently throttle a later attempt even though
no card appeared. For caller-managed delivery, a zero throttle plus bounded
event-driven retries avoids that interaction. Mark the event delivered only
after a true result; discard it when it becomes irrelevant and limit repeats.
Do not turn a missing HUD into an unbounded notification loop or treat a card
attempt as guaranteed failure reporting during early load.

Stock `BP_Notification_Area` uses both `AddMessageBySlot` and
`ExpireMessageWithKey`, providing an inspection target for explicit expiry.
Automatic grouping behavior and the exact inventory-removal callers are not
established by the text-card contract.

## Replacing a stock macro card

On Steam build 27024100 the native unavailable message uses key
`VoyageMacro`, HUD list slot 3 and zero throttle. This slot is independent of
the player's macro binding. Only use that key and list when intentionally
updating the game's macro result. Keep unrelated cards on their own keys.

With empty Group and zero Delay, a matching key in the list reuses the
widget, updates its text and refreshes a positive duration. The widget class
is selected at creation. An immediate custom write can therefore change the
card style while the later native write wins the text. Changing input
priority alone did not fix that ordering in game.

Capture the result, wait with `DelayUntilNextFrame`, then resolve the live
controller and post the result to the same key and list. A timer scheduled
  for the next tick can still run in the input frame. The delayed update
  replaces the native text but cannot suppress its initial display.
  A brief flicker can remain.

## Editor declarations and reinspection

An editor-only declaration used to construct a `MessageContent` value must
match the complete native struct, including field order and types. A mirror
containing only the visible text fields is insufficient for Blueprint struct
expressions. The inspected contract has 30 fields and occupies 360 bytes;
matching the size alone is not proof that the fields match. The table above is
a usage subset, not a struct declaration. UObject declarations exposing selected
properties do not justify a partial value-struct mirror.

When implementing this interface or investigating a mismatch, use the public
[asset inspection tools](../tools/voyage_tools/docs/asset-inspection.md) to inspect the current
`MessageContent` mapping and these stock packages:

- `/Game/Game/BP_VoyagePlayerController`: selected class and duration defaults.
- `/Game/UI/Game/Message/BP_LootMessage`: displayed fields and widget layout.
- `/Game/UI/Game/Message/BP_MainInGameMessageList`: message-list class.
- `/Game/Blueprints/Interactives/Notificaton_Areas/BP_Notification_Area`:
  stock sending and explicit expiry calls.

For return and throttle behavior, follow `VoyagePlayerController.AddMessageBySlot`
from its reflected exec thunk to the implementation with the public
[executable inspection tools](../tools/native_access/docs/executable-inspection.md). Reflection
construction helpers are not the function body. Editor declarations support
compilation; the packaged Blueprint calls the game's native implementation.
