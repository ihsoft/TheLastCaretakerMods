# TheNorthPack

The HUD shows your temperature throughout North Bastion, including inside warm buildings and at the Transfer Gate. On a portable FLO TH-5 heater, the left display shows stored heat (%) and the right display shows the temperature at the heater (°C).

Build a candidate from the repository root:

```sh
python -B -m mods.TheNorthPack.build_the_north_pack
```

Requires a LogicMods loader such as DML. If you used the standalone prototypes, disable `TH5Panel` and `NorthBastionTemperature` when installing TheNorthPack.
