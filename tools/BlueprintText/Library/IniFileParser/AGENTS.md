# INI parser library index

The library supplies native UObject Blueprint assets for mod-owned copies. Choose the source
by the configuration's shape:

- [Flat parser](Project/Content/BlueprintTextLibrary/BP_IniFileParser.uasset): one case-sensitive key space; section
  headers do not create namespaces.
- [Sectioned parser](Project/Content/BlueprintTextLibrary/BP_SectionedIniFileParser.uasset): section/key pairs and
  presence checks for optional or empty sections.
- [Integration](integration.md#add-to-a-mod-project): duplicate the chosen source asset,
  prepare its game API dependency and retain the consumer's saved asset.
- [Interface and flat grammar](integration.md#blueprint-interface): object
  lifetime, getters, fallbacks, bounds and value syntax.
- [Sectioned grammar](integration.md#sectioned-parser): section identity,
  presence and malformed-header behavior.
- [Flat settings schema validator](VoyageModSettings.psm1): check a shipped INI against its JSON schema
  using the [public validation command](../../../mod-setup.md#runtime-ini-preparation).
- [Schema validator tests](Test-VoyageModSettings.ps1): run with the repository
  PowerShell launcher after changing schema or INI validation.
- [Maintenance checks](integration.md#validation-and-maintenance): validate a
  parser change and distinguish editor coverage from consumer game checks.
- [Settings lifecycle](../../../../docs/runtime-configuration-patterns-knowledge.md):
  choose when to reload settings and how to distribute the complete INI.
