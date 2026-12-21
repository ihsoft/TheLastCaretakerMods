"""Read the stock Windows Game.ini hierarchy for the primary asset profile."""

import re


# Unreal precedence, from base to platform overrides. Only the base and project
# defaults are required in the stock distribution.
_GAME_LAYERS = (
    ("Engine/Config/BaseGame.ini", True),
    ("Engine/Config/Windows/BaseWindowsGame.ini", False),
    ("Voyage/Config/DefaultGame.ini", True),
    ("Voyage/Config/Custom/Steam/DefaultGame.ini", False),
    ("Engine/Config/Windows/WindowsGame.ini", False),
    ("Voyage/Config/Windows/WindowsGame.ini", False),
    ("Voyage/Config/Windows/Custom/Steam/WindowsGame.ini", False),
)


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


def read_settings(game, *, key_folder="Latest"):
    layers = []
    with game.open_paks(key_folder=key_folder) as pak:
        for path, required in _GAME_LAYERS:
            try:
                layers.append(pak.read_text(path))
            except FileNotFoundError:
                if required:
                    raise ValueError(f"Missing {path} in stock packages") from None
    return parse_settings(layers)
