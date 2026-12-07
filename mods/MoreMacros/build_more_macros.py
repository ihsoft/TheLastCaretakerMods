"""Cook the More Macros assets and build a DML candidate from a clean project copy."""
import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MOD = Path(__file__).resolve().parent
REPO = MOD.parents[1]
sys.path.insert(0, str(REPO / "tools"))
from run_powershell import run_windows_powershell
from unreal_coordination import engine_slot


def literal(value):
    return "'" + str(value).replace("'", "''") + "'"


def shared(operation):
    """Invoke the public PowerShell pipeline and return its structured result."""
    with tempfile.TemporaryDirectory() as directory:
        result = Path(directory) / "result.json"
        command = (
            "$ErrorActionPreference='Stop'\n"
            f"Import-Module {literal(REPO / 'tools/VoyageModPipeline.psm1')}\n"
            f"$value = {operation}\n"
            f"if ($null -eq $value) {{ [IO.File]::WriteAllText({literal(result)}, 'null') }} "
            f"else {{ ConvertTo-Json -InputObject $value -Depth 12 | Set-Content -Encoding UTF8 -LiteralPath {literal(result)} }}"
        )
        if run_windows_powershell(["-Command", command]):
            raise RuntimeError(f"Shared operation failed: {operation.split()[0]}")
        return json.loads(result.read_text(encoding="utf-8-sig"))


def project_copy(destination):
    return Path(shared(f"New-VoyageModProjectCopy -ModRoot {literal(MOD)} -Destination {literal(destination)}"))


CATALOGUE_ROOT = "/Game/Data/Assets/Macros/"
ACTION_ROOT = "/Game/Mods/MoreMacros/Actions/"
PACKAGES = (
    CATALOGUE_ROOT + "DA_Macro_FillTasks",
    # Saved bindings reference the original icon package.
    "/Game/Mods/FillTheTasks/T_FillTasks",
    ACTION_ROOT + "BP_FillTasks",
    "/Game/Mods/MoreMacros/BP_MacroCore",
    "/Game/Mods/MoreMacros/ModActor",
)


def catalogue_pak(output, project, engine):
    registry = project.parent / "Saved/Cooked/Windows/Voyage/AssetRegistry.bin"
    dump = output / "catalogue-readback"
    with (output / "catalogue-readback.log").open("w") as log:
        subprocess.run([str(engine / "Engine/Binaries/Win64/UnrealEditor-Cmd.exe"), str(project),
                        "-run=DumpAssetRegistry", f"-Path={registry}", f"-OutDir={dump}",
                        "-PackageName", "-Tag", "-unattended", "-nop4", "-nullrhi"],
                       stdout=log, stderr=subprocess.STDOUT, check=True)
    pages = []
    for path in sorted(dump.glob("*.txt")):
        data = path.read_bytes()
        pages.append(data.decode("utf-16" if data.startswith(b"\xff\xfe") else "utf-8-sig"))
    report = "\n".join(pages)
    names = set(re.findall(r"^\s*(/[^\s]+) : \d+ item\(s\)", report, re.MULTILINE))
    if names != set(PACKAGES):
        raise ValueError(f"Unexpected cooked catalogue package names. See {dump}")
    for package in PACKAGES:
        name = package.rsplit("/", 1)[1]
        asset = f"{package}.{name}"
        if package.startswith(CATALOGUE_ROOT):
            if not all(f"{asset}, {value}" in report for value in ("Macro", name)):
                raise ValueError(f"Missing macro primary ID for {asset}. See {dump}")
        elif package.startswith(ACTION_ROOT):
            if f"{asset}, /Script/Engine.BlueprintGeneratedClass'{asset}_C'" not in report:
                raise ValueError(f"Missing generated action class for {asset}. See {dump}")
    manifest = output / "registry-files.json"
    manifest.write_text(json.dumps({"schemaVersion": 1, "files": [{
        "source": str(registry), "mountPath": "../../../Voyage/Mods/MoreMacrosCatalogue/AssetRegistry.bin"
    }]}), encoding="utf-8")
    result = shared(f"& {literal(REPO / 'tools/New-VoyagePak.ps1')} -Manifest {literal(manifest)} "
                    f"-OutputRoot {literal(output / 'registry-pak')} -EngineRoot {literal(engine)}")
    return result["pakPath"]


def build(args):
    published = (MOD / "version.txt").read_text().strip()
    if not re.fullmatch(r"0|[1-9][0-9]*", published):
        raise ValueError("Invalid published version")
    version = f"V{int(published) + 1}"
    run_args = f" -OutputRoot {literal(args.output_root.resolve())}" if args.output_root else ""
    output = Path(shared(f"New-VoyageModRun -ModRoot {literal(MOD)}{run_args}"))
    game = literal(args.game_root.resolve())
    fingerprint_path = output / "game-fingerprint.json"
    shared(f"& {literal(REPO / 'tools/Get-VoyageBuildFingerprint.ps1')} -GameRoot {game} -OutputPath {literal(fingerprint_path)}")
    fingerprint = json.loads(fingerprint_path.read_text(encoding="utf-8-sig"))
    build_id = fingerprint["steam"]["buildId"]
    override = " -IgnorePinnedGameVersion" if args.ignore_pinned_game_version else ""
    shared(f"& {literal(REPO / 'tools/Assert-VoyageModGameBuild.ps1')} -ModRoot {literal(MOD)} -ActualSteamBuildId {literal(build_id)}{override}")
    project = project_copy(output / "Project")
    packages = "@(" + ",".join(map(literal, PACKAGES)) + ")"
    engine = args.engine_root.resolve()
    with engine_slot("Cook MoreMacros"):
        assets = shared(
            f"Invoke-VoyageModCookAssets -ModRoot {literal(MOD)} -ProjectFile {literal(project)} "
            f"-EngineRoot {literal(engine)} -OutputRoot {literal(output)} -Packages {packages} -TaggedPackages {packages}"
        )
        pak = catalogue_pak(output, project, engine)
    cook = shared(f"New-VoyageModContainer -ModRoot {literal(MOD)} -Stage {literal(assets['stage'])} "
                  f"-OutputRoot {literal(output / 'package')} -GameRoot {game} -Packages {packages} "
                  f"-ParserVersion UE5_8 -ContainerName MoreMacros -CompanionPak {literal(pak)}")
    descriptor = output / "package/Mods/MoreMacrosCatalogue/MoreMacrosCatalogue.uplugin"
    descriptor.parent.mkdir(parents=True)
    shutil.copyfile(MOD / "Build" / descriptor.name, descriptor)
    archive = output / f"MoreMacros-{version}.zip"
    container = literal(cook["container"])
    shared(f"& {literal(REPO / 'tools/New-VoyageVortexArchive.ps1')} -Container {container} "
           f"-Archive {literal(archive)} -LogicMods -ContentPluginDescriptor {literal(descriptor)}")
    sources = ",".join(literal(path) for path in (MOD, REPO / 'tools/VoyageModPipeline.psm1', REPO / 'tools/UnrealCookSupport'))
    dirty = " -AllowDirtySource" if args.allow_dirty_source else ""
    manifest = shared(
        f"& {literal(REPO / 'tools/New-VoyageReleaseManifest.ps1')} -ReleaseRoot {literal(output)} "
        f"-Mod MoreMacros -Version {version} -Container {container} -Archive {literal(archive)} "
        f"-SourcePath @({sources}) -GameRoot {game} -LogicMods -ContentPluginDescriptor {literal(descriptor)}{dirty}"
    )
    validation = output / "validation-summary.json"
    validation.write_text(json.dumps({"container": cook["validation"], "gameplay": "pending"}, indent=2))
    result = dict(status="built", archivePath=str(archive), releaseManifestPath=manifest["manifestPath"],
                  validationSummaryPath=str(validation), steamBuildId=build_id)
    for scratch in (cook["stage"], project.parent):
        shared(f"Remove-VoyageModScratch -ModRoot {literal(MOD)} -RunRoot {literal(output)} -Path {literal(scratch)}")
    (output / "build-result.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-root", type=Path)
    parser.add_argument("--engine-root", type=Path, default=Path("P:/UnrealEngine/UE_5.8"))
    parser.add_argument("--game-root", type=Path, default=Path("P:/SteamLibrary/steamapps/common/Voyage"))
    parser.add_argument("--allow-dirty-source", action="store_true")
    parser.add_argument("--ignore-pinned-game-version", action="store_true")
    print(json.dumps(build(parser.parse_args()), indent=2))
