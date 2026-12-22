# Voyage Tools

Use the public Python API for mod producers and scripts. For one-off tasks,
use the command in the relevant guide or its subcommand help.

| Task | Guide |
| --- | --- |
| Generate or check local Voyage editor declarations and clean up unused stubs | [Editor declarations for Blueprint graphs](docs/release-build.md#editor-declarations-for-blueprint-graphs) |
| Keep a cooked game Blueprint as a parent, preserve placed instances or generate editor declarations | [Cooked Blueprint inheritance](docs/release-build.md#inheriting-a-cooked-game-blueprint) |
| Import a stock DataAsset, redirect a soft reference or an enum-keyed map entry, or refresh VoyageItem declarations | [DataAsset imports](docs/release-build.md#importing-editable-stock-dataassets) |
| Pack a plugin registry or other explicitly mapped extra files into a PAK | [Additional-file PAK](../AssetPackaging/docs/pak-files.md) |
| Find, read or extract an individual file from stock PAKs or one mod PAK | [PAK reader](docs/asset-inspection.md#read-pak-files) |
| Find, summarize, or extract a game asset | [Asset inspection](docs/asset-inspection.md) |
| Check a loose cooked package before packing | [Cooked package readback](docs/asset-inspection.md#read-a-loose-cooked-package) |
| Regenerate a project mesh on game updates or validate a packed Nanite mesh | [StaticMeshes in Python builds](docs/release-build.md#derived-staticmeshes) |
| Give a project DataAsset a Voyage primary ID during cook | [Voyage primary assets](docs/release-build.md#voyage-primary-assets) |
| Diagnose a native tool under time and memory limits | [Native diagnostics](docs/toolchain-validation.md#bounded-native-diagnostic) |
| Run a mod build or diagnose a failure | Command in `mods/<Mod>/AGENTS.md` and [build results](docs/release-build.md#release-producers) |
| Change a producer or inspect a container | [Stock patches](docs/release-build.md#stock-patches), [project builds](docs/release-build.md#maintained-unreal-projects) or [container verification](docs/release-build.md#release-container-verification) |
| Fix or set up localization | [Translation errors](docs/localization.md#fix-translations), [gathered text](docs/localization.md#check-the-gathered-text), [plugin targets](docs/localization.md#set-up-a-target) or [Localize for Blueprint calls](docs/localization.md#localize-for-blueprint-calls) |
| Package, inspect, install, retain, or restore a release | [Release installation](docs/release-installation.md) |
| Repair a missing or invalid published binary, or change a toolchain | [Toolchain maintenance](docs/toolchain-maintenance.md) |
| Maintain the jmap fork | [Build jmap with Cargo](docs/toolchain-maintenance.md#jmap-fork) |
| Diagnose an unexpected native tool result or test a toolchain change | [Toolchain validation](docs/toolchain-validation.md) |
