"""Stock Asset Manager settings and native defaults for the editor mirror."""

import re

from .assets import mappings
from .native import read


def _object_path(value):
    if value["SubPathString"]:
        raise ValueError("Expected a top-level primary asset")
    path = value["AssetPath"]
    return path["PackageName"] + "." + path["AssetName"]


def normalize(capture, reflection):
    """Reject partial captures before registering either half of the mapping."""
    settings = capture["settings"]
    defaults = capture["defaults"]
    expected = {name for name in reflection.classes if not name.endswith("_C")
                and any(base.name == "VoyageBaseDataAsset" for base in reflection.lineage(name))}
    if not expected or expected != defaults.keys():
        raise ValueError(f"Primary asset CDOs differ from USMAP: {sorted(expected ^ defaults.keys())}")
    fields = reflection.classes["VoyageBaseDataAsset"].properties
    for key, kind in (("Type", "Struct<PrimaryAssetType>"), ("PrimaryAssetNameOverride", "Name"),
                      ("Name", "Text"), ("Description", "Text"), ("DescriptionFooter", "Text")):
        if str(fields[key].type) != kind:
            raise ValueError(f"Review the editor declaration for VoyageBaseDataAsset.{key}")
    scans = {}
    for row in settings["PrimaryAssetTypesToScan"]:
        kind = row["PrimaryAssetType"]
        if kind in scans:
            raise ValueError(f"Duplicate scan for {kind}")
        scans[kind] = {
            "base": row["AssetBaseClass"],
            "directories": sorted({d["Path"] for d in row["Directories"]}),
            "assets": sorted({_object_path(a) for a in row["SpecificAssets"]}),
            "blueprints": row["bHasBlueprintClasses"],
            "editorOnly": row["bIsEditorOnly"],
            "dynamic": row["bIsDynamicAsset"],
        }
    profile = {
        "schema": 1,
        "managerDeterminesId": settings["bShouldManagerDetermineTypeAndName"],
        "guessInEditor": settings["bShouldGuessTypeAndNameInEditor"],
        "typeRedirects": settings["PrimaryAssetTypeRedirects"],
        "idRedirects": settings["PrimaryAssetIdRedirects"],
        "exclude": sorted({d["Path"] for d in settings["DirectoriesToExclude"]}),
        "scans": dict(sorted(scans.items())),
        "types": {name: cdo["Type"]["Name"] for name, cdo in sorted(defaults.items())},
        "names": {name: cdo["PrimaryAssetNameOverride"] for name, cdo in sorted(defaults.items())
                  if cdo["PrimaryAssetNameOverride"] != "None"},
    }
    render(profile)
    return profile


def _text(value, pattern=r"\w+"):
    if not isinstance(value, str) or not re.fullmatch(pattern, value, re.ASCII):
        raise ValueError(f"Unsupported primary asset name or path: {value!r}")
    return f'TEXT("{value}")'


def _paths(values, *, objects=False):
    pattern = r"(?:/[\w-]+)+" + (r"\.\w+" if objects else "")
    return "{" + ", ".join(_text(v, pattern) for v in sorted(set(values))) + "}"


def render(profile):
    """Only effective editor inputs enter the shared editor support cache."""
    if profile["schema"] != 1 or "VoyageBaseDataAsset" not in profile["types"]:
        raise ValueError("Unsupported Voyage primary asset profile")
    if profile["managerDeterminesId"] is not True or profile["guessInEditor"] is not True:
        raise ValueError("Review changed Asset Manager ID policy")
    # Redirects resolve references to old IDs. They do not define new IDs.
    lines = ["static const TMap<FName, FNativeDefault> NativeDefaults = {"]
    for name, kind in sorted(profile["types"].items()):
        override = profile["names"].get(name, "None")
        lines.append(f"    {{{_text(name)}, {{{_text(kind)}, {_text(override)}}}}},")
    lines += ["};", "static const TArray<FString> Excluded = " + _paths(profile["exclude"]) + ";"]
    scans = []
    for kind, row in sorted(profile["scans"].items()):
        module, _, base = row["base"].partition(".")
        if module != "/Script/Voyage" or base not in profile["types"] or row["editorOnly"]:
            continue
        if row["blueprints"] or row["dynamic"]:
            raise ValueError(f"Unsupported native data asset scan for {kind}")
        paths = _paths(row["directories"])
        assets = _paths(row["assets"], objects=True)
        scans.append(f"    {{{_text(kind)}, {{{_text(base)}, {paths}, {assets}}}}},")
    if not scans:
        raise ValueError("No native Voyage primary asset scans")
    return "\n".join([*lines, "static const TMap<FName, FScan> Scans = {", *scans, "};", ""])


def editor_source(build):
    manifest = mappings(build).with_name("mapping-manifest.json")
    profile = read(manifest).get("primaryAssets")
    if profile is None:
        raise ValueError(f"Missing primary asset profile for Steam build {build} in {manifest}. "
                         "Obtain the reviewed manifest or capture with python -B -m tools.mappings "
                         "--primary-assets-only and register the offline candidate.")
    return render(profile)
