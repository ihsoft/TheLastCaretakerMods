# Release producers and container verification

## Release producers

Build/cook/package contracts remain with their owning mods. Start with the
selected mod's index and public producer instead of assembling Unreal/retoc
commands manually. A producer that launches Unreal build, generation or cook
must start outside the restricted sandbox from the first invocation, including
a retry with the game version override. Follow the selected producer's documented
engine requirements and the [execution rule](../docs/game-derived-data-rule.md).

For a requested candidate, run the owning producer first. Python builds warn
when the installed Steam build differs from the accepted pin and proceed with
the installed build. For PowerShell, retry a pin mismatch with
`-IgnorePinnedGameVersion`. The
producer still checks current inputs and records the actual build. Resolve a
reported mapping gap through the [mapping guide](mappings.md), then retry.
After a successful build, use the owning installation entry point and request
an in-game test. Mods with a coupled INI must install its complete archived copy
through the [shared settings installation](release-installation.md#install-a-candidate-with-settings);
a container-only installation is insufficient for them.
Keep the same ZIP and manifest for release selection; no post-test rebuild is
needed for compatibility metadata. The [release rule](../docs/release-and-installation-rule.md)
owns candidate and publication status.
Each producer derives the next numbered version from its mod's `version.txt`
and writes exactly `<Mod>-V<N>.zip`. Use the `Tmp/<Mod>/` output directory to
label an experiment or attempt; do not pass a descriptive release version.
Publication-time changes to the target number follow the release rule.

The following links are a lookup for work on the named mod, not implementation
examples or shared build/installation contracts:

| Mod | Candidate producer | Mod index |
| --- | --- | --- |
| BoatHUDTotalResources | [Build-BoatHUDTotalResources.ps1](../mods/BoatHUDTotalResources/Build-BoatHUDTotalResources.ps1) | [Index](../mods/BoatHUDTotalResources/AGENTS.md) |
| ContainerLidLabel | [build_container_lid_label.py](../mods/ContainerLidLabel/build_container_lid_label.py) | [Index](../mods/ContainerLidLabel/AGENTS.md) |
| DonkLiftKeyboardControl | [Build-DonkLiftRelease.ps1](../mods/DonkLiftKeyboardControl/Build-DonkLiftRelease.ps1) | [Index](../mods/DonkLiftKeyboardControl/AGENTS.md) |
| ElectrifiedBoat | [Build-ElectrifiedBoat.ps1](../mods/ElectrifiedBoat/Build-ElectrifiedBoat.ps1) | [Index](../mods/ElectrifiedBoat/AGENTS.md) |
| MooringCable60m | [build_mooring_cable_60m.py](../mods/MooringCable60m/build_mooring_cable_60m.py) | [Index](../mods/MooringCable60m/AGENTS.md) |
| Railgun | [Build-Railgun.ps1](../mods/Railgun/Build-Railgun.ps1) | [Index](../mods/Railgun/AGENTS.md) |
| ScopeFix | [build_scope_fix.py](../mods/ScopeFix/build_scope_fix.py) | [Index](../mods/ScopeFix/AGENTS.md) |
| StableGyro | [Build-StableGyro.ps1](../mods/StableGyro/Build-StableGyro.ps1) | [Index](../mods/StableGyro/AGENTS.md) |
| VoyageAutoLoader | [Build-VoyageAutoLoader.ps1](../mods/VoyageAutoLoader/Build-VoyageAutoLoader.ps1) | [Index](../mods/VoyageAutoLoader/AGENTS.md) |

The selected producer owns its fingerprint and provenance gates; a development
probe or another mod's builder is not a substitute.

Some preparation phases require a closed game even without `-Install`. The
selected producer checks its own preconditions and reports a running game;
there is no separate game-status or version preflight on the normal path. Do
not manually bypass its source or manifest gates.

For an already-built release, skip build/cook and use the producer's release
manifest through the [installation guide](release-installation.md). A build
manifest is not an installer input. Keep exact commands and stage-specific
details with the owning producer or its mod documentation.

## Python builds

Run the module shown in the mod README from the repository root with
Python 3.11 or later. [Voyage Tools](voyage_tools/__init__.py) reads one
ignored file, `voyage.local.toml`, at the repository root. Set local paths
once per checkout. Relative paths start at that root.

```toml
[paths]
game_root = 'D:/SteamLibrary/steamapps/common/Voyage'
engine_root = 'D:/UnrealEngine/UE_5.8'
```

Only engine operations need `engine_root`. Build arguments are reserved for
choices specific to the mod. The three current Python producers need none.
The API allocates a fresh directory below `Tmp/<Mod>/` and records local
source changes in the manifest. Installation has its own dirty-source policy.
Use the returned `releaseManifestPath` under the run's `output/` directory
for the [Python installer](release-installation.md#python-candidates). Building never installs.

Stock producers declare changes through `StockMod`. A relocated Blueprint
can request a child at its original identity. The generator receives both
package names from that declaration. For maintained additive projects,
`DmlMod` adds ModActor to the declared relative assets. Its optional
`ini_schema` selects a file in `Settings/`, the maintained flat parser
and the complete `Assets/<Mod>.ini`. Run the mod's settings validator after
editing the schema or defaults. These producers run the published tools
directly. The bounded runner uses the Windows .NET Framework x64 compiler
and the repository's Windows job implementation in the disposable build area.

## Release container verification

```powershell
$check = & .\tools\Test-VoyageContainer.ps1 -Container '<exact .utoc>'
$check = & .\tools\Test-VoyageContainer.ps1 -Container '<exact .utoc>' `
    -ExpectedPackageList '<release-owned expected-paths.txt>'
```

The tool verifies one exact container and returns `status`, `packageCount`,
`packageSetMatches`, `reportPath`, and `packageListPath`. Supply an independently
maintained expected package list when exact scope matters; comparing the
container against its own returned list is circular. Without an expectation,
`packageSetMatches` is null. Read the detailed report only for a failed or
unexpected result.

The check does not establish mount precedence, game compatibility, or gameplay
behavior. For an already-built release, continue with the
[installation guide](release-installation.md). Tool-development regressions
belong in [toolchain validation](toolchain-validation.md).
