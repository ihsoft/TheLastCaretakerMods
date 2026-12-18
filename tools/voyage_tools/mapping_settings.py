"""Read only the stock Windows Game.ini hierarchy for the primary asset profile."""

import hashlib
import re
import struct

from .assets import stock_containers
from .inspection import _load_runtime, _read_lock


def _mount(provider, image, paths):
    # The UE_REGISTER_ENCRYPTION_KEY layout reviewed in Extract-VoyageAssetRegistry
    # (c0511dd). Bind to the current stock installation, never a fixed build RVA.
    # Keep the value inside this operation. Only accept a verified v12 index.
    from CUE4Parse.Encryption.Aes import FAesKey
    from CUE4Parse.UE4.Objects.Core.Misc import FGuid
    from System import Array, Byte
    from System.Security.Cryptography import Aes, PaddingMode

    pattern = b"\x40\x55\x48\x8b\xec\x48\x83\xec\x30"
    for i in range(8):
        pattern += bytes((0xc7, 0x45, 0xd0 + i*4)) + b"(.{4})"
        if i == 3:
            pattern += b"\x0f\x10\x45\xd0"
    pattern += b"\x0f\x10\x4d\xe0\x0f\x11\x01\x0f\x11\x49\x10.....\xc3"
    matches = re.findall(pattern, image.code.data, re.S)
    if len(matches) != 1:
        raise ValueError("Unrecognized stock PAK registration in this executable")
    material = Array[Byte](b"".join(matches[0]))
    aes = Aes.Create()
    try:
        aes.Key = material
        for path in paths:
            with path.open("rb") as file:
                end = file.seek(-221, 2)
                guid, flag, magic, version, start, size, digest = struct.unpack("<16sBIIQQ20s", file.read(61))
                if ((guid, flag, magic, version) != (bytes(16), 1, 0x5a6f12e1, 12)
                        or start + size > end or size % 16 or not 0 < size <= 64*1024*1024):
                    raise ValueError(f"Unsupported stock PAK footer in {path}")
                file.seek(start)
                index = aes.DecryptEcb(Array[Byte](file.read(size)), getattr(PaddingMode, "None"))
                if hashlib.sha1(bytes(index)).digest() != digest:
                    raise ValueError(f"Stock PAK index integrity check failed for {path}")
        provider.SubmitKey(FGuid(0, 0, 0, 0), FAesKey(material))
        return material
    finally:
        aes.Dispose()


def _bool(value):
    return {"True": True, "False": False}[value]


def _paths(value, pattern):
    if value in ("", "()"):
        return []
    if not re.fullmatch(r"\(" + pattern + r"(?:," + pattern + r")*\)", value):
        raise ValueError(f"Unsupported primary asset scan paths: {value}")
    return re.findall(pattern, value)


def _scan(value):
    match = re.fullmatch(
        r'\(PrimaryAssetType="(\w+)",AssetBaseClass="?(/Script/\w+\.\w+)"?,'
        r'bHasBlueprintClasses=(\w+),bIsEditorOnly=(\w+),Directories=(.*?),'
        r'SpecificAssets=(.*?),Rules=\(.*\)\)', value)
    if not match:
        raise ValueError(f"Unsupported Asset Manager scan rule: {value}")
    kind, base, bp, editor, dirs, assets = match.groups()
    objects = []
    for path in _paths(assets, r'"(/[\w/-]+\.\w+)"'):
        package, name = path.split(".")
        objects.append(dict(AssetPath=dict(PackageName=package, AssetName=name), SubPathString=""))
    return dict(PrimaryAssetType=kind, AssetBaseClass=base, bHasBlueprintClasses=_bool(bp),
                bIsEditorOnly=_bool(editor), bIsDynamicAsset=False,
                Directories=[dict(Path=p) for p in _paths(dirs, r'\(Path="(/[\w/-]+)"\)')],
                SpecificAssets=objects)


def parse_settings(layers):
    settings = dict(PrimaryAssetIdRedirects=[], PrimaryAssetTypeRedirects=[], DirectoriesToExclude=[])
    scans = []
    for content in layers:
        active = False
        for line in map(str.strip, content.splitlines()):
            if line.startswith("["):
                active = line.casefold() == "[/script/engine.assetmanagersettings]"
            elif active and line and not line.startswith(";"):
                key, _, value = line.partition("=")
                if key == "+PrimaryAssetTypesToScan":
                    if value not in scans:
                        scans.append(value)
                elif key == "-PrimaryAssetTypesToScan":
                    scans.remove(value)
                elif key == "!PrimaryAssetTypesToScan":
                    scans.clear()
                elif key in ("bShouldGuessTypeAndNameInEditor", "bShouldManagerDetermineTypeAndName"):
                    settings[key] = _bool(value)
                elif key.lstrip("+-.!") in (*settings, "PrimaryAssetTypesToScan"):
                    raise ValueError(f"Review changed Asset Manager setting: {key}")
    settings["PrimaryAssetTypesToScan"] = [_scan(value) for value in scans]
    return settings


def read_settings(game, image):
    _load_runtime()
    from CUE4Parse.FileProvider import DefaultFileProvider
    from CUE4Parse.UE4.Versions import EGame, VersionContainer
    from System import Array, StringComparer
    from System.IO import DirectoryInfo, FileInfo, SearchOption

    paths = [p.with_suffix(".pak") for p in stock_containers(game)
             if p.stem != "global" and p.with_suffix(".pak").is_file()]
    if not paths:
        raise ValueError("Missing stock Game.ini containers")
    layers = ["Engine/Config/BaseGame.ini", "Engine/Config/Windows/BaseWindowsGame.ini",
              "Voyage/Config/DefaultGame.ini", "Voyage/Config/Custom/Steam/DefaultGame.ini",
              "Engine/Config/Windows/WindowsGame.ini", "Voyage/Config/Windows/WindowsGame.ini",
              "Voyage/Config/Windows/Custom/Steam/WindowsGame.ini"]
    with _read_lock:
        provider = DefaultFileProvider(DirectoryInfo(str(paths[0].parent)), SearchOption.TopDirectoryOnly,
                                       VersionContainer(EGame.GAME_UE5_8), StringComparer.OrdinalIgnoreCase)
        material = None
        try:
            for path in paths:
                provider.RegisterVfs(FileInfo(str(path)))
            material = _mount(provider, image, paths)
            files = {f.Path: f for f in provider.Files.Values if f.Path in layers}
            for required in (layers[0], layers[2]):
                if required not in files:
                    raise ValueError(f"Missing {required} in stock packages")
            return parse_settings(bytes(files[k].Read()).decode("utf-8-sig") for k in layers if k in files)
        finally:
            provider.Dispose()
            if material is not None:
                Array.Clear(material, 0, material.Length)
