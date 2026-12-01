# TheNorthPack

The HUD shows your temperature throughout North Bastion, including inside warm buildings and at the Transfer Gate. On a portable FLO TH-5 heater, the left display shows stored heat (%) and the right display shows the temperature at the heater (°C).

Build a candidate from the repository root with the shared launcher:

```powershell
python -B tools/run_powershell.py mods/TheNorthPack/Build-TheNorthPack.ps1
```

Requires DML. If you used the standalone prototypes, disable `TH5Panel` and `NorthBastionTemperature` when installing TheNorthPack.
