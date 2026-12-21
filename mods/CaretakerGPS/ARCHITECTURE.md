# CaretakerGPS architecture

The [maintained project](Project/Voyage.uproject) owns two assets.
`ModActor` tracks the local character, camera and navigation targets.
`Readout` displays map coordinates, heading, depth and optional guidance
to the right of the health and charge bars. GPS has no input bindings.

## HUD attachment

`BindHud` waits for the local player controller and locator subsystem. It
subscribes to possession and locator changes before starting `FindHost`.
The event graph owns the subscriptions, their handlers and the timer calls.

`FindHost` uses `ResolveChargeOverlay` to get the controller's `VoyageHUD`.
It looks up the name `Playing` in `GameStateTopWidgets` and reads
`BatteryWidget` from that instance. The field is a generic `Widget`.
After casting it to `VoyageCharacterBatteryWidget`, the actor creates the
readout and attaches it to the overlay that contains `ChargeProgressBar`.

The HUD can still be initializing when the actor starts. The lookup retries
every 0.5 seconds for up to 60 attempts and stops after attachment. A change
of possession detaches the old display and restarts the lookup.

In `Readout`, the bottom of the text stack is anchored to the bottom right
of the charge overlay. Its vertical offset includes the health row (32 UI
units), the gap between rows (2) and the font adjustment (6). The horizontal
offset leaves room for the pressure warning. When guidance rows collapse,
the remaining text stays aligned with the bottom of the health panel.

## Readings and visibility

Attaching the readout runs the first sea-level check immediately.
Both timer events share this check.
`GetCharacterOrDriver` resolves the character from the local pawn. The check
compares character Z with `VoyageSeabedSettings.Generator.SeaLevelZ`.
A dry compartment below that level still qualifies.

Only one reading timer runs at a time. Each mode stops the other timer
before starting its own and leaves an active timer on its existing schedule.

| Character | Timer | Work |
| --- | --- | --- |
| At or above sea level, or unavailable | `CheckSeaLevel` every 1 s | `WaitForDive` hides the readout once. Subsequent checks skip display and guidance updates. |
| Below sea level | `Sample` every 0.25 s | `EnsureDiveTimer` selects the fast interval. The same check updates the readout, including on the first submerged sample. |

Changing possession clears both reading timers. Sampling resumes when
the readout attaches to the new HUD.

`DisplayNavigation` updates the following readings before guidance.

| Graph | Input and convention |
| --- | --- |
| `DisplayCoordinates` | Divide character X and Y by 10,000 and show two decimal places. |
| `DisplayHeading` | Add 90° to camera yaw, normalize, round and wrap to 0–359°. `CompassDirection` selects one of eight labels. |
| `DisplayDepth` | Subtract character Z from sea level and divide by 100 for metres. |

## Target selection

Locator registration, updates and removal mark the target for a fresh lookup.
`HideUntilNextDive` also requests a lookup for the next visible sample.
`UpdateGuidance` reuses the target key and name between lookups.

1. `ReadMinimapWaypoint` takes the virtual locator in group `Minimap` named
   `Waypoint` as the fallback.
2. `ReadSelectedLocators` checks loaded components for `Locator_Selected`.
   A single selection takes priority. An unloaded POI has no component to test.
3. An empty key or multiple selections hide both guidance rows. Otherwise
   `DisplayRangeAndBearing` reads the current target position and computes
   horizontal distance and compass bearing from the character.

## Editor declarations

The [member list](Project/EditorSupport/Declarations.json) selects the fields,
methods and delegates used by the graphs. The [Voyage Tools generator](../../tools/voyage_tools/docs/release-build.md#editor-declarations-for-blueprint-graphs)
uses the reviewed mappings and native reflection for the installed game to
produce [RuntimeContracts.h](Project/EditorSupport/Source/Voyage/RuntimeContracts.h).
The header records the source Steam build. The [editor plugin](Project/EditorSupport.json)
provides these declarations to Unreal Engine 5.8. The game supplies the runtime
types. Keep the execution pins on `GetCharacterOrDriver` and `TestLocatorFlag`
as required by their reflected signatures.

Check these stock Blueprints when the HUD or map changes.

| Stock source | What to verify |
| --- | --- |
| `BP_VoyageHUD` | The `Playing` entry selects `BP_PlayingWidget` |
| `BP_PlayingWidget` | The bound `BatteryWidget` is a `BP_CharacterBatteryWidget` |
| `BP_CharacterBatteryWidget` | Charge bar and parent overlay used for positioning |
| `BP_VoyageMapOverlayWidget` | Grid scale and cursor distance |
| `BP_MinimapWidget.HoldWaypoint` | Identity of the virtual waypoint |

The [accepted game build](game-build.json) tracks compatibility separately
from the source of the declarations. If an update changes these Blueprints
or GPS behavior, recheck the affected conventions. If the mappings or native
signatures change, compare the HUD fields, character lookup, locator functions and
delegates, selection flag and sea-level field with the installed game.

## In-game checks

Select the cases affected by the HUD or guidance change.

- Dive from the surface and allow up to one second for the first reading.
  Check that readings update every 0.25 seconds and the next check hides
  GPS on resurfacing. Repeat the crossing and enter a dry compartment
  below sea level.
- If a macro has a keyboard shortcut, use it while submerged. Confirm
  that the macro runs and GPS keeps updating.
- Load a save below sea level and check that exactly one readout appears.
  Enter and leave the helm, then dive again. Check that the readout returns
  once and keeps tracking the character.
- Compare coordinates with the map and turn the camera to check heading.
- Check alignment with the bottom of the health panel with and without a
  target. Confirm that the pressure warning stays clear of the text.
- Set a Minimap waypoint, select a loaded locator, then clear the selection.
  The waypoint should return. Check that multiple selections hide guidance.
  Change the waypoint while GPS is hidden and check it on the next dive.
