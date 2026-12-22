# StableGyro gameplay checks

Choose the affected scenarios when changing behavior or consumed game contracts.
For established compatibility, see
[architecture](ARCHITECTURE.md#validation-boundary) and
[native altitude compatibility](ALTITUDE-CONTROL.md#compatibility-boundary).

| Changed contract | Required scenarios |
| --- | --- |
| Localized labels | In English and Russian, enter the Gyro with the minimap enabled. Check both map hints, the pitch reset hint and the player label on the map. Recreate the HUD after switching languages. Check for clipped text and overlapping hints. |
| Pitch and actions | W/S in both directions, release hold, both limits, reset once while held, exit/re-entry and disabled pitch on lifecycle paths; remapped controls, preserved stock actions and conditional cargo hint. Cook must retain all three action-value bindings plus cargo event bindings. |
| Altitude braking/hold | Partial/full throttle, threshold crossing, positive and negative Vz acquisition, Ctrl release and delayed reacquisition; positive and zero ascent/descent deceleration, later exact hold and re-entry with climb inertia. |
| Ctrl cap and contact | Preserve existing upward inertia/natural decay while rejecting renewed upward acceleration; allow unrestricted descent, including below the Collective threshold. Exercise release, controller change, EndPlay, invalid references, contact cooldown, swept blocking hits and initial penetration. |
| Independent flight flags | Both flags independently and together; entry reload, native assistance restoration, no saved HoverPitchScale reset with altitude disabled, no XY physics-velocity access with horizontal control disabled, and continued operation of the other control paths. |
| Horizontal damping | Climb, descent, neutral, directional and reversing input; contact release, no Z modification, and no horizontal-state reset from the vertical Collective gate. |
| Four-port/cargo lifecycle | Four simultaneous connections, short/held cargo input and once-per-press behavior, shared live hold threshold in input/hint, saved extra connections loaded with four-port mode disabled, late restoration and native two-port behavior in disabled mode. |
| Mesh/HUD/fuel/settings | Plate placement, detail/material appearance; compass heading from camera and visibility with the vehicle HUD; fuel capacity/consumption without refilling or losing stored resources; missing/invalid settings and next-entry reload. |
| Minimap controls and hints | Inspect press hides/shows only the minimap once per press; both Open Map and Toggle minimap cards remain beside health/charge without obstructing notifications. Check that the shared horizontal row packs cards by their content width without overlap or a fixed inter-card gap; remapped keys, held Inspect, exit/re-entry, fullscreen map open/close from both minimap states, and HUD/UI scaling. |
| Map rendering and settings | Player marker stays centered during flight; POIs and explored regions remain visible; no ship paths/course drawing escapes the map. Coverage 6 means about 3 km to each edge. Opacity affects background and icons together, including after re-entry; compare positive opacity, zero and one, plus missing/invalid INI values. Zero must prevent minimap creation and hide Toggle while Open Map still works; recreate the HUD/restart after settings edits. |
| Interactive map | Third action opens the complete stock map chrome; test pan/zoom, markers, cursor coordinates/distance, Escape close and restored gyro controls/HUD. The full-screen view must not follow the pawn while being panned or inherit passive-map opacity. |
