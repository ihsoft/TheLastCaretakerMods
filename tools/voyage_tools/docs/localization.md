# Unreal localization

## Fix translations

When the producer reports `Incomplete localization`, use the affected culture,
namespace and key printed with each asset location. Identical labels can have
different keys. Edit the indicated **project** archive. The gathered archive
under `Tmp/` is a working copy with entries for new keys.

- **Missing translation** — if the entry is absent, copy it from the gathered
  archive into the same namespace. Fill in `Translation.Text`. For a new
  culture, start with the entire gathered archive.
- **Stale translation** — compare the old and current source in the error.
  Set `Source.Text` to the current source and review `Translation.Text` against
  it. Preserve the key and any format arguments.

The archive is JSON. Preserve Unicode and its nested `Subnamespaces` and
`Children`. Unreal may write UTF-16 with a byte-order mark. An editor that
detects the encoding or Python's `json.loads(path.read_bytes())` can read it.

Run the same producer again. A successful summary such as
`"localization": {"Labels": {"en": "9/9", "ru": "9/9"}}` counts required
keys. The build saves the translation check in
`output/localization/Labels/validation.log` for a content plugin or
`localization/Localize/<phase>/validation.log` for
[Blueprint Localize](#localize-for-blueprint-calls). Unreal's CSV counts words.
If a label is missing despite full coverage, [check the gathered text](#check-the-gathered-text).

## Choose text keys

Choose a stable namespace and key for each meaning in context. Reuse them
only when every use should share a translation and future wording changes.
Identical English text alone is insufficient. For example, a button and a
door status can both say `Open` in English and need different translations.

| Use | Blueprint text literal | Russian |
| --- | --- | --- |
| Button action | `NSLOCTEXT("UI", "OpenAction", "Open")` | Открыть |
| Door status | `NSLOCTEXT("UI", "OpenState", "Open")` | Открыто |

Keep both keys even if Gather groups them under one source. If distinct
meanings share a key, a complete translation count cannot reveal the mistake.

## Check the target

- For a missing script or mismatched cultures, compare the plugin target name,
  native culture, culture list and paths in the two [project scripts](#set-up-a-target).
- For a gather or compile failure, inspect `stdout.log` in the reported
  target folder. For conflicts, use the reported `<Target>_Conflicts.txt`
  and manifest to locate assets sharing a key but supplying different text.
- Keep generated manifests, native archives, reports, `.locmeta` and
  `.locres` in disposable copies. Bring back only reviewed translations and
  intentional project settings or asset changes.

## Localize for Blueprint calls

Use `Localize(SourceText) → Text` when a project-backed patch or LogicMod
builds a label in a graph. The call reads a String Table owned by the mod.
No startup actor, content plugin, extra Asset Registry or language switch in
the caller is required. For a plugin with a [declared target](#set-up-a-target)
use its normal localized `FText` directly.

The game must execute the call. Static properties read directly by the game,
such as the display name in an input asset, cannot invoke a Blueprint.
Changing languages takes effect on the next call. An existing label needs
its normal refresh or widget recreation.

1. From the repository root, run `python -B -m tools.BlueprintText.localize Example`,
   replacing `Example` with the mod directory name. This launches Unreal on
   a disposable copy of the shared library. Copy both returned assets into
   `mods/Example/Project/Content/Mods/Example/Localization/` before preparing
   the mod's authoring copy. Keep their paths and names. The Blueprint holds
   a direct reference to the relocated table. Keep `ST_Localize` empty in
   source. An existing pair can be reused without running the command.
2. In the calling graph, insert the pure function through
   [CallTemplates](../../BlueprintText/docs/blueprint-workspace.md#create-reflected-native-call-nodes)
   with operation `/Game/Mods/Example/Localization/BFL_Localize.BFL_Localize_C::Localize`.
   Set `in:SourceText`'s `DefaultTextValue` to e.g.
   `NSLOCTEXT("Example", "OpenMap", "Open Map")` or wire the original keyed
   text. Feed the result into the display or the format pattern input.
   `Get ID from Text` reads the [namespace and key](#choose-text-keys) from
   the input `FText`. Converting it to a string first loses that identity.
   Use a namespace without `|` and ordinary keys without key metadata.
3. Create `Project/Config/Localization/Localize_Gather.ini` from the
   [Gather script below](#3-save-the-unreal-commandlet-scripts). Replace
   `ExampleText` throughout with `Localize`. Include only the authored
   packages that supply these literals, exclude stubs and
   `Content/Mods/Example/Localization/*`. Set the native culture and list
   each culture once, including the native one. Omit `ModulesToPreload=Voyage`
   for a project without that module. The Gather script alone drives this
   route. Skip the plugin descriptor, loading path and Compile script.
4. Run the usual mod producer. It detects the pair at the paths above.
   The first run lists [missing translations](#fix-translations) and gives
   the generated archive path for each language. Keep reviewed non-native
   archives in `Project/Content/Localization/Localize/<culture>/Localize.archive`.
   Repeat the same build. No extra producer calls are needed.

The build writes reports under `<run>/localization/Localize/<phase>/`.
It checks the gathered keys and fills only the disposable table before cook.
Each entry uses `culture|namespace|key`. The library chooses a supported
language via Unreal's culture hierarchy, falls back to the native culture,
and returns the input text when the entry is absent. Only the two native
assets are needed at runtime. Check the manifest against expected labels
as described [below](#check-the-gathered-text).

## Set up a target

For a first translation, follow the steps below, then
[check the gathered text](#check-the-gathered-text). No GUI, extra producer
code or separate localization command is needed. Subsequent builds use the
usual producer. A plugin with no declared targets skips gathering.

The example uses mod `Example`, plugin `ExampleCatalogue`, target
`ExampleText`, native English (`en`) and Russian (`ru`). Replace those
three names consistently. Use a mod-specific target name. Paths below
start at `mods/Example/`. The project is `Project/Voyage.uproject`.

### 1. Supply the plugin descriptor

For the default `UPluginMod` catalogue, create
`Build/<Mod>Catalogue.uplugin` under the mod root, outside `Project/`.
The producer uses this file in place of the automatically generated
descriptor. A plugin with an explicit name uses
`Build/<Plugin>.uplugin`. For a project without a content plugin, first
choose the [appropriate catalogue layout](release-build.md#maintained-unreal-projects)
with the mod owner. Adding a translation archive alone cannot enable it.

If a descriptor exists, preserve its fields and other targets. Otherwise,
use the descriptor from the mod's own previous ZIP at
`Voyage/Mods/<Plugin>/<Plugin>.uplugin` and add the target to its array.
For a first build, use this complete content-only template for
`Build/ExampleCatalogue.uplugin`.

```json
{
  "FileVersion": 3,
  "Version": 1,
  "VersionName": "1.0",
  "FriendlyName": "Example Catalogue",
  "Category": "Content",
  "CanContainContent": true,
  "EnabledByDefault": true,
  "ExplicitlyLoaded": false,
  "Modules": [],
  "LocalizationTargets": [
    { "Name": "ExampleText", "LoadingPolicy": "Game" }
  ]
}
```

Keep the content plugin enabled. For game localization supply the
`LocalizationTargets` array with `Name` matching the scripts and resources
and `LoadingPolicy` set to `Game`. Keep the plugin filename unchanged.
The target name does not replace the plugin name.

### 2. Choose the packages and register the target

Use project-relative file patterns. Map `/Game/` to `Content/`. Include
authored packages even when their virtual paths lie outside the mod folder.
This example includes the mod's Blueprints and widgets and separate item
and skill directories. Replace the example filters in **both** files below
with paths that cover the real assets. Keep them narrow. For stand-ins
inside an included tree, add explicit exclusions such as the `Stubs`
directory below. The cook's `BlueprintText.Role=stub` marker does not
serve as a gather path filter. Check the manifest for unwanted sources.

Merge this section into `Project/Config/DefaultEditor.ini`. Generate a
fresh target GUID once with `python -B -c "import uuid; print(uuid.uuid4().hex.upper())"`.
Replace the sample GUID. Use the array reset only in a project replacing
the inherited default target with its first target. Preserve any other
configured targets. Keep the target declaration on one line.

```ini
[/Script/Localization.LocalizationSettings]
!GameTargetsSettings=ClearArray
+GameTargetsSettings=(Name="ExampleText",Guid=AE635A2CE98A42C8BFAA1A8947F43C25,RequiredModuleNames=("Voyage"),GatherFromTextFiles=(IsEnabled=False),GatherFromPackages=(IsEnabled=True,IncludePathWildcards=((Pattern="Content/Mods/Example/*"),(Pattern="Content/Data/Assets/Items/Example/*"),(Pattern="Content/Data/Assets/Skill/Example/*")),ExcludePathWildcards=((Pattern="Content/L10N/*"),(Pattern="Content/Mods/Example/Stubs/*")),FileExtensions=((Pattern="uasset"),(Pattern="umap")),ShouldGatherFromEditorOnlyData=False),NativeCultureIndex=0,SupportedCulturesStatistics=((CultureName="en"),(CultureName="ru")))
```

Merge the loading path into `Project/Config/DefaultGame.ini`.

```ini
[Internationalization]
+LocalizationPaths=%GAMEDIR%Content/Localization/ExampleText
```

### 3. Save the Unreal commandlet scripts

The editor settings describe the Dashboard target. The producer runs the
following saved scripts in a disposable copy. Keep their names, cultures
and paths consistent with the target. The example assumes the project's
editor support provides the `Voyage` module.

`Project/Config/Localization/ExampleText_Gather.ini`

```ini
[CommonSettings]
ModulesToPreload=Voyage
SourcePath=Content/Localization/ExampleText
DestinationPath=Content/Localization/ExampleText
ManifestName=ExampleText.manifest
ArchiveName=ExampleText.archive
NativeCulture=en
CulturesToGenerate=en
CulturesToGenerate=ru

[GatherTextStep0]
CommandletClass=GatherTextFromAssets
IncludePathFilters=Content/Mods/Example/*
IncludePathFilters=Content/Data/Assets/Items/Example/*
IncludePathFilters=Content/Data/Assets/Skill/Example/*
ExcludePathFilters=Content/L10N/*
ExcludePathFilters=Content/Mods/Example/Stubs/*
PackageFileNameFilters=*.uasset
PackageFileNameFilters=*.umap
ShouldGatherFromEditorOnlyData=false

[GatherTextStep1]
CommandletClass=GenerateGatherManifest

[GatherTextStep2]
CommandletClass=GenerateGatherArchive

[GatherTextStep3]
CommandletClass=GenerateTextLocalizationReport
bWordCountReport=true
WordCountReportName=ExampleText.csv
bConflictReport=true
ConflictReportName=ExampleText_Conflicts.txt
```

`Project/Config/Localization/ExampleText_Compile.ini`

```ini
[CommonSettings]
SourcePath=Content/Localization/ExampleText
DestinationPath=Content/Localization/ExampleText
ManifestName=ExampleText.manifest
ArchiveName=ExampleText.archive
ResourceName=ExampleText.locres
NativeCulture=en
CulturesToGenerate=en
CulturesToGenerate=ru

[GatherTextStep0]
CommandletClass=GenerateTextLocalizationResource
bValidateFormatPatterns=true
```

### 4. Build and bring back translations

Run the mod's [normal candidate producer](release-build.md#build-a-candidate)
from the repository root. Use the run directory printed on failure or the
one containing the returned release manifest. Look in
`output/localization/ExampleText/`. With untranslated required entries,
expect `Incomplete localization` before the ZIP is produced.
If the producer succeeds without the expected target in its summary,
check the catalogue name and the descriptor in the ZIP. If it reports
`0/0` for a target with player-facing text, check the package filters
and the saved text identities.

[Check the manifest](#check-the-gathered-text) and use the generated
`ru/ExampleText.archive` to create
`Project/Content/Localization/ExampleText/ru/ExampleText.archive`.
[Fill the translations](#fix-translations) and run the same producer again.
When adding a language, extend the Dashboard culture list and both scripts,
then repeat for the new culture. Preserve existing translations.

Keep the descriptor, project settings, both scripts, authored assets and
reviewed non-native archives. Leave the manifest, native archive, reports
and compiled files in the build run. The plugin PAK receives
`Content/Localization/ExampleText/ExampleText.locmeta` and one
`<culture>/ExampleText.locres` under the same target directory.

## Check the gathered text

Use this check on first localization, when adding a new display path or
when the observed text differs from the expected translation. A full
count covers only required keys Unreal actually gathered. It cannot
detect a missing package, a raw string or a runtime overwrite.

1. List the text players should see, including alternate states. With
   [BPT](../../BlueprintText/docs/blueprint-workspace.md#start-a-workspace),
   inspect the saved DataAsset fields, UMG defaults, bindings and every
   graph that writes the displayed text. Trace each write back to its
   source, including branch and select inputs, parameters and format
   patterns. A design-time widget label may never reach the live screen.
2. For each mod-owned label use localizable `FText` with a stable
   [namespace and key](#choose-text-keys) and native source. For example, a text literal can use
   `NSLOCTEXT("Example.Status", "LinkError", "LINK ERROR")`. Keep the
   identity through to the widget. A raw string converted to text at runtime
   supplies no gatherable text identity. Keep existing stock string-table
   references and keys. Reserve culture-invariant text for intentional
   symbols. A dynamic number can remain a value in a localizable format.
3. Open `output/localization/ExampleText/ExampleText.manifest` for a plugin or
   `localization/Localize/<phase>/Localize.manifest` for Localize from this run.
   Look through `Children` and nested `Subnamespaces`. For each source check
   `Source.Text` and every entry in `Keys` (`Key` and `Path`). Join namespace
   segments with dots. An empty root namespace is valid. Blueprint paths
   may name a function and script bytecode. Match each expected identity,
   then inspect unexpected owners. If one is missing, check its asset
   filter and saved text expression before editing translations.
4. Compare each required identity with the matching culture archive.
   A successful rebuild confirms the checked translations. In game,
   exercise every display state in the native and translated languages.
   Verify stock lookups separately. A preview or complete manifest alone
   cannot establish which writer wins at runtime.

| Display source | Expected evidence |
| --- | --- |
| Item and skill deliberately share a description | Verify both saved references use the same namespace, key and source. One translation suffices. A single manifest location cannot prove both consumers. |
| Two labels share wording but have different keys | Find both keys, even if grouped under one source. |
| Stock name from a string table | Preserve the lookup. Check its result in game. No duplicate mod-owned literal is needed. |
| A screen switches between link failure, normal and critical temperature | Trace all three assignments. Expect three distinct localizable messages or their actual shared format and localized arguments. Check all three live states. |
