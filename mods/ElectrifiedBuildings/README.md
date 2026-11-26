# ElectrifiedBuildings

Adds electrical sockets to building controls with one identifiable power inlet.
Requires DML. See [BUILD.md](BUILD.md) for authoring, validation and installation.

Choose one download:

- **Standard — Original power rules.** Draw up to 30 kW from each added outlet. The building keeps its original power inlet and has no added battery.
- **Expanded — Flexible power connections.** Supply or draw power through bidirectional sockets with a 200 Wh building reserve. The added sockets have no power limit of their own.

Install only one variant. Both contain the same mod; their INI defaults differ.
Settings live in `Voyage/Content/Paks/LogicMods/ElectrifiedBuildings.ini`.
Set `AddedSocketBandwidthKW` to the power limit in kW for each added socket.
It applies in either supported direction. Set it to `0` to remove the limit.
Reload your save after editing them. Installing either package replaces that INI.

From the repository root:

```powershell
python -B tools/run_powershell.py mods/ElectrifiedBuildings/Build-ElectrifiedBuildings.ps1 -AllowDirtySource
```
