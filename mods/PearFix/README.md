# PearFix

Historical mod, unsupported since game Update 6.

Automatically repairs orchard trees whose own fruit blocks growth or
harvesting after loading a save or returning to an area. If two pears compete
for the same slot, the tree keeps one fully ripe pear. A brief `Pears fixed: N`
message shows how many repairs succeeded. Requires DML.

Build a candidate with:

```powershell
python -B tools/run_powershell.py mods/PearFix/Build-PearFix.ps1 -AllowDirtySource
```

See [build operations](BUILD.md) for installation and validation.
