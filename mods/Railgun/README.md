# Railgun

Adds a buildable, powered ship-mounted railgun.

Aim at the magazine to open its inventory or enter the gun. Hold the third
character interaction (V by default) to fill the six-round magazine from any
ammo stacks you carry. If you still carry ammunition when the gun is full,
the quick-reload hint turns gray. When you run out of ammunition, the hint disappears.

The railgun can charge fully and fire through minor damage. At 25% damage
by default, the lower panel pulses red and the battery can hold only 5% of
the energy for a shot. Repair the gun below the damage threshold and supply
power to charge it again. The HUD shows the actual charge throughout.
To tune this behavior, change `CriticalDamagePercent` and
`DamagedChargeLimitPercent` in the INI, then re-enter the gun.

Settings: [Railgun.ini](Assets/Railgun.ini), installed at
`<game directory>/Voyage/Content/Paks/Railgun.ini`.

Build from the repository root (see [build details](BUILD.md)):

```powershell
python -B tools/run_powershell.py mods/Railgun/Build-Railgun.ps1
```
