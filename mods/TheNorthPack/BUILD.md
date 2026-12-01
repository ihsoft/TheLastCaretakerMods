# Building TheNorthPack

Run [Build-TheNorthPack.ps1](Build-TheNorthPack.ps1) through the [shared PowerShell launcher](../../tools/powershell-execution.md). The producer accepts `-OutputRoot`, `-EngineRoot`, `-GameRoot`, `-AllowDirtySource` and `-IgnorePinnedGameVersion`. It prepares a disposable copy of the maintained project and cooks three tagged packages under `/Game/Mods/TheNorthPack/`. For editing use [New-TheNorthPackProjectCopy.ps1](New-TheNorthPackProjectCopy.ps1) with a fresh destination under `Tmp/TheNorthPack/`. For installation pass the resulting release manifest to the shared installer with `-ExpectedMod TheNorthPack -LogicMods`.

## Installation

The [shared installer](../../tools/release-installation.md#release-installation) places the three container files in `Voyage/Content/Paks/LogicMods`. DML loads the manager from this package. When replacing the standalone prototypes, disable both `NorthBastionTemperature` and `TH5Panel` so only one manager updates each display.
