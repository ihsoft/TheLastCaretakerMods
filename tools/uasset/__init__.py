"""Optional maintenance and diagnostics for the Voyage UAsset forks."""

from pathlib import Path

from tools.voyage_tools.native import BIN, read


def uasset_api_bundle(folder: Path = BIN / "UAssetAPI") -> Path:
    """Check the standalone diagnostic bundle, including older local publications."""
    manifest = folder / "publish-manifest.json"
    setup = "Run python -m tools.uasset prepare api"
    if not manifest.is_file():
        raise FileNotFoundError(f"Missing UAssetAPI at {folder}. {setup}")
    try:
        meta = read(manifest)
        files = {f["path"]: f["length"] for f in meta["files"]}
    except (ValueError, KeyError, TypeError) as error:
        raise ValueError(f"Invalid UAssetAPI manifest: {manifest}. {setup}") from error
    actual = {p.name: p.stat().st_size for p in folder.iterdir() if p.is_file() and p != manifest}
    if (meta.get("kind") != "Voyage canonical UAssetAPI bundle" or meta.get("targetFramework") != "net10.0"
            or not {"UAssetAPI.dll", "ZstdSharp.dll", "Newtonsoft.Json.dll"} <= actual.keys()
            or len(meta["files"]) != len(files) or files != actual):
        raise ValueError(f"Invalid UAssetAPI publication: {folder}. {setup}")
    return folder


def load_uasset_api(folder: Path = BIN / "UAssetAPI"):
    """Use the same CoreCLR and JSON runtime as in-process stock inspection."""
    from tools.voyage_tools.inspection import load_coreclr
    folder = uasset_api_bundle(folder.resolve())
    load_coreclr()
    from System.Reflection import Assembly
    for library in ("Newtonsoft.Json", "ZstdSharp", "UAssetAPI"):
        path = folder / (library + ".dll")
        assembly = Assembly.LoadFrom(str(path))
        if library == "UAssetAPI" and Path(assembly.Location) != path:
            raise RuntimeError(f"Unexpected UAssetAPI: {assembly.Location}")
