# Package additional files in a PAK

`create_pak(files, output)` runs UnrealPak once to create the archive.
It then uses the [shared PAK reader](../../voyage_tools/docs/asset-inspection.md#read-pak-files)
to check the exact mounted paths and bytes. Use it for extra files
such as a content-plugin registry. It does not generate registries, cook assets,
assemble IoStore containers or install files.

Python producers pass an iterable of source paths and exact mount paths.
The [content plugin](../../voyage_tools/docs/release-build.md) uses this operation for its registry.

```python
from pathlib import Path
from tools.voyage_tools import create_pak

source = Path("Tmp/Example/build/AssetRegistry.bin")
mount = "../../../Voyage/Mods/ExampleCatalogue/AssetRegistry.bin"
result = create_pak([(source, mount)], Path("Tmp/Example/build/extra-pak"))
```

The command line accepts a JSON manifest. Relative sources resolve from
the manifest directory.

```json
{
  "schemaVersion": 1,
  "files": [
    {
      "source": "AssetRegistry.bin",
      "mountPath": "../../../Voyage/Mods/ExampleCatalogue/AssetRegistry.bin"
    }
  ]
}
```

```sh
python -B -m tools.voyage_tools pak Tmp/Example/build/extra-files.json --output Tmp/Example/build/extra-pak
```

Set `paths.engine_root` in `voyage.local.toml` to the installation directory
containing `Engine/`. The host selects the Windows or Linux UnrealPak.
Verification uses the [prepared CUE4Parse reader](../../voyage_tools/docs/release-build.md#prepare-a-checkout).
It requires no game installation, stock keys or USMAP.
The output directory must be fresh, unlinked and below repository `Tmp/`. Selected output
for a mod belongs under its `Tmp/<Mod>/` directory. Inputs must be existing files.
Only archive creation uses the shared process runner. Verification runs
in the Python process. Neither step launches the editor or runs a cook.

Every mount path starts with `../../../` and uses canonical forward-slash
segments. Traversal after that prefix, empty segments, response-file injection,
Windows device names, duplicate destinations (case-insensitive) and file/directory
collisions are rejected before output creation. Different directories may contain
the same basename. The tool opens the completed PAK once with `open_pak`,
checks the mounted index against the requested paths, then compares each
entry with its source in memory. It reads the mount point from the archive.

Success returns `status: passed`, `pakPath`, `fileCount`, `mountPoint` and
`reportPath`. The output contains `files.pak`, the response
file, creation logs and `result.json`. The report keeps the `../../../`
prefix in `mountPoint`, including for a root mount. A failed verification
leaves the PAK and creation logs for inspection without a success report.
Keep source files stable during the operation; a byte mismatch fails validation.

A content plugin replaces the container's companion PAK with the verified
file. The producer owns all entries and their mount destinations.

For changes to request or verification logic, run
`python -B -m unittest tools.AssetPackaging.tests.test_packaging`. For native packaging changes,
also exercise the public command with files in different target directories and
check a consumer's final package. Existing archive inspection and byte readback
are part of the operation, not an additional mod-specific test.
