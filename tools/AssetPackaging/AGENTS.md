# Asset packaging helpers

Use the public operations for these tasks.

- [Native DataAsset readback](../project_assets/docs/data-asset-readback.md) reads saved project
  state through Unreal reflection.
- [Additional-file PAK](docs/pak-files.md): package an explicit source/mount-path
  list and verify the produced archive.

For tool changes, `tests/test_packaging.py` covers PAK mount paths and byte
preservation without Unreal. Check changes to native reading through the public
operation on disposable inputs.
