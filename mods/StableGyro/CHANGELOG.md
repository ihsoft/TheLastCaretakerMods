# Changelog

## Next

- Repositioned the four cable ports so neighboring cables hang about 69 cm apart when the Gyro is level.
- Added Russian translations for the map, minimap and pitch reset hints and the “You” label on the map.

## V10

- Support for Update 8.0 (v0.12.0.656598)

## V9

- Added heating ability. Gyro engine now generates heat when burning petrol. Can be adjusted via the `EngineHeatPerResource` setting.

## V8

- Support for Update 7 (v0.11.0.655540)

## V7

- Added a compass to the Gyro.
- Added a player-centered minimap with the stock player marker and POIs, configurable coverage and transparency.
- Minimap opacity defaults to 0.6; setting it to 0 disables the minimap and its toggle hint while keeping Open Map available.
- Added Open Map on the third action (V by default) and Toggle minimap on Inspect (G by default), with compact hints beside health and charge.
- The full-screen map supports the stock map controls, markers, cardinal directions and cursor coordinates/distance.

## V6

- Fixed abnormally low fuel consumption by restoring the stock default.
- Replaced FuelConsumptionPerMinute with FuelConsumption, defaulting to 250.0 in StableGyro.ini.

## V5

- Added INI settings for fuel capacity and base fuel consumption, with stock game values as defaults.
- Added Nanite support for cable-port bases and reduced the geometry used for ray tracing.
- Altitude stabilization and pitch reset now follow the game's remapped controls.
- Added configurable descent braking for a smooth transition into altitude hold.
- Added separate INI switches for altitude stabilization and horizontal speed control.
- Improved lifting capacity with updated rotor-pitch tuning and an advanced HoverPitchScale setting, defaulting to 2.5.
- Raised the default throttle threshold for altitude stabilization from 50% to 65%.
