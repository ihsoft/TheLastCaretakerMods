# Unreal localization for content plugins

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

Run the same producer again. A successful summary such as
`"localization": {"Labels": {"en": "9/9", "ru": "9/9"}}` counts required
keys. The build also saves the translation check in
`output/localization/Labels/validation.log`. Unreal's CSV counts words.

## Check the target

- For a missing script or mismatched cultures, compare the plugin target name,
  native culture, culture list and paths in the two [project scripts](#set-up-a-target).
- For a gather or compile failure, inspect `stdout.log` in the reported
  target folder. For conflicts, use the reported `<Target>_Conflicts.txt`
  and manifest to locate assets sharing a key but supplying different text.
- Keep generated manifests, native archives, reports, `.locmeta` and
  `.locres` in disposable copies. Bring back only reviewed translations and
  intentional project settings or asset changes.

## Set up a target

Use this section when adding localization to a new or existing
[content plugin](release-build.md#maintained-unreal-projects). Projects
without declared targets skip gathering. The mod producer needs no custom
localization code.

1. Declare `"LocalizationTargets": [{"Name":"Labels","LoadingPolicy":"Game"}]`
   in `Build/<Plugin>.uplugin`, using your target name throughout.
2. In a working copy, configure a game target in Localization Dashboard.
   Select the native culture and translations. Gather localizable text from
   the authored package paths, excluding editor-only data. Save the target
   settings in `Config/DefaultEditor.ini` and its game loading path in
   `Config/DefaultGame.ini` under `[Internationalization]` with
   `+LocalizationPaths=%GAMEDIR%Content/Localization/Labels`.
3. Keep the corresponding Unreal scripts in `Config/Localization/`.
   `Labels_Gather.ini` gathers from assets, generates the manifest, updates
   archives and reports conflicts. `Labels_Compile.ini` generates resources.
   Both use `Content/Localization/Labels` for source and destination.
   Update both scripts when changing target settings.
4. Author native text in the assets. Run the usual producer and use
   [the gathered translations](#fix-translations) to populate
   `Project/Content/Localization/Labels/<culture>/Labels.archive` for each
   non-native culture. Rebuild.

Voyage Tools runs Unreal's `GatherText` in a disposable project and checks
the translations before creating the release ZIP. Only `Labels.locmeta` and
`<culture>/Labels.locres` enter the plugin's `Content/Localization/Labels/`
in the PAK.
