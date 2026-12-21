# Temperature indicators

## Character HUD

The loader creates `/Game/Mods/TheNorthPack/ModActor`. The manager reads the survival temperature for the local character or vehicle driver. It obtains the initial reading from the controller's survival component and receives subsequent readings through temperature notifications. It schedules the HUD update for the next tick so the stock battery widget has finished its own update before the mod writes the label in °C.

The manager keeps the numeric label visible across the North Bastion snow weather zone, including open water. After subscribing to `OnActorRestored`, it checks the loaded weather-volume actors once. Both paths identify the northern volume by its `DA_WeatherPreset_Snow_Biome_Default` preset and cache the component. This lets the HUD find the zone when a save loads at sea. At each HUD update, the manager compares the player's horizontal distance from the component's current world position with its current `Radius`.

The label also stays visible in the four stock Location areas `NorthBastion`, `ArchSnowBiome` (Transfer Gate), `AlpineSurveySnowbiome` and `OutpostASnowBiome`. Elsewhere the stock temperature threshold controls visibility. Locator arrival, departure and changes of possession refresh the context. At startup a 0.5 s retry stops once the reading and widget are ready, or after 30 s. The manager has no frame tick and releases its delegates and timers on EndPlay.

## FLO TH-5 front panel

The manager subscribes to `OnActorRestored` before taking a single snapshot of loaded small heaters. Both paths call `EnsureHeaterPanel`, which checks for an existing panel before attaching one to the heater's `RootMesh`. This covers heaters already placed in the save and heaters restored after the manager starts.

Each panel owns one 0.5 s timer for both readings. Without a local camera, or beyond 10 m from it, the callback returns before sampling either value. Within range, the left label rounds `GetHeatFraction() × 100` to show stored heat. The right label rounds `GetFeltTemperatureAt` at the heater mesh's world position. A heater and a nearby character can therefore show different temperatures.

A changed label requests a manual redraw. The text widget has no Tick or animations, and the widget component has automatic ticking disabled. The panel clears its timer on EndPlay.

## Editor-input provenance

The three shipped Blueprints (`ModActor`, `PanelComponent` and `Readout`) are mod-owned.
The [local selection](Project/EditorSupport/Declarations.json) supplies
[generated Voyage declarations](../../tools/voyage_tools/docs/release-build.md#editor-declarations-for-blueprint-graphs).
The [small heater stand-in](Project/Content/Blueprints/Modules/Utility/Heating/BP_Module_Heater_Small.uasset)
supplies the stock class identity for discovery. Voyage supplies the real heater.

`PaintBatteryTemperature` reads the stock threshold and sets the visibility of
`TemperatureRoot` directly. For a warm reading shown in the north, `ApplyWarmColor`
updates the optional `TemperatureBorder` with the warm color. Leave cold colors
to the game's own handler. Keep `TemperatureBaseValue` read-only and avoid
calling the private temperature handler.

Recheck `VoyageWeatherVolumeActor.Volume.WeatherPreset` and the northern
preset path if a game update changes how `VoyageWorld2` defines weather zones.
