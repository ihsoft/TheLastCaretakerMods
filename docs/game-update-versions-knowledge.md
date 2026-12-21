# Game updates and executable versions (observed mapping)

The Last Caretaker names substantial game changes as Updates. A new Update can
spend time in beta while the previous Update remains the main branch. Players
can therefore use both at once, and a mod may need separate downloadable files
for each supported Update. A later Steam build within one Update is not by
itself evidence that the game's relevant behavior changed.

| Game Update | Observed channel or game version | `Voyage.exe` numeric file version | Local observation |
| --- | --- | --- | --- |
| Update 5.5 | Main while Update 6 was in beta | `5.8.1.0` | Historical |
| Update 6 | Beta during the observed overlap | `5.8.2.0` | Historical |
| Update 7 | `0.11.0.655540` | `5.8.2.0` | Historical |
| Update 8 | `0.12.0.656598` | `5.8.2.0` | Installed on 2026-12-17 (Steam build `27464364`) |

Historical observations do not establish Steam branch availability. When
publishing mappings, omit a zero fractional part in the Update label
(`Update 8`, `Update 5.5`). Preserve every component of the displayed game
version in the USMAP filename and manifest.

Multiple Updates share the same executable version. Check the Update label
and game version in the main menu to distinguish them. On Windows, the numeric `FileVersionRaw` of
`Voyage.exe` exposes this value; its text `FileVersion` may instead say
`UE5-CL-0`:

```powershell
(Get-Item -LiteralPath '<GameRoot>\Voyage.exe').VersionInfo.FileVersionRaw.ToString()
```

Do not infer an Update number merely from the Unreal Engine editor or parser
version.

The main-menu build string has a separate source. On Steam build `27024100`
the shipping executable formats `Early Access - 0.11.0.655540`, while the
Windows numeric file version of both executables is `5.8.2.0`. Use the
[display version reader](../tools/mappings/docs/mappings.md#read-the-installed-games-display-version)
for mapping filenames.

Use the Update label and displayed game version to describe player-facing
compatibility. Steam build ID remains an exact technical identity for reviewed
mappings, saved game-derived inputs, source provenance, and build evidence.
Those identities answer different questions: a build change can require new
mappings or fresh inputs without requiring a new compatibility claim for the
same Update. A change of Update deserves review of the mod's affected game
contracts and an in-game test before claiming support.
