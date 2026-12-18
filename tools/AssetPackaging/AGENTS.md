# Asset packaging helpers

Use the public PowerShell operations, not these internal workers:

- [Native DataAsset readback](../data-asset-readback.md) reads saved project
  state through Unreal reflection.
- [Additional-file PAK](../pak-files.md): package an explicit source/mount-path
  list and verify the produced archive.

For tool changes, `test_packaging.py` covers PAK mount paths and byte
preservation without Unreal. Check changes to native reading through the public
operation on disposable inputs.
