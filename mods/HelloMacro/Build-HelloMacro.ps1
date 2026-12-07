[CmdletBinding()]
param(
    [string]$OutputRoot,
    [string]$EngineRoot='P:/UnrealEngine/UE_5.8',
    [string]$GameRoot='P:/SteamLibrary/steamapps/common/Voyage',
    [switch]$AllowDirtySource
)
$ErrorActionPreference='Stop'
$tools=(Resolve-Path "$PSScriptRoot/../../tools").Path
if (!$env:CODEX_UNREAL_QUEUE_LEASE) {
    Import-Module "$tools/unreal-coordination.psm1"
    Invoke-UnrealQueueEntry -ScriptPath $PSCommandPath -Parameters $PSBoundParameters -Operation 'Build HelloMacro'
    return
}
Import-Module "$tools/VoyageModPipeline.psm1"
$mod=$PSScriptRoot
$version='V'+(1+[int](Get-Content "$mod/version.txt" -Raw))
$run=New-VoyageModRun -ModRoot $mod -OutputRoot $OutputRoot
$null=& "$tools/Get-VoyageBuildFingerprint.ps1" -GameRoot $GameRoot -OutputPath "$run/game-fingerprint.json"
$build=(Get-Content "$run/game-fingerprint.json" -Raw | ConvertFrom-Json).steam.buildId
& "$tools/Assert-VoyageModGameBuild.ps1" -ModRoot $mod -ActualSteamBuildId $build
$project=New-VoyageModProjectCopy -ModRoot $mod -Destination "$run/Project"

# Borrow editor declarations and the public receiver only in the disposable project.
$sdk=(Resolve-Path "$mod/../MoreMacros/Project").Path
$inputs=@('EditorSupport','EditorSupport.json','Content/Game/Input/Character','Content/Mods/MoreMacros/BP_MacroCore.uasset')
foreach ($inputPath in $inputs) {
    $dst="$run/Project/$inputPath"
    [IO.Directory]::CreateDirectory((Split-Path $dst)) | Out-Null
    Copy-Item -LiteralPath "$sdk/$inputPath" -Destination $dst -Recurse
}
$action='/Game/Mods/MoreMacros/Actions/HelloMacro/BP_HelloWorld'
$definition='/Game/Data/Assets/Macros/DA_Macro_HelloWorld'
$packages=@($action,$definition,'/Game/Mods/HelloMacro/T_HelloWorld')
$cook=Invoke-VoyageModCookAssets -ModRoot $mod -ProjectFile $project -EngineRoot $EngineRoot -OutputRoot $run -Packages $packages -TaggedPackages $packages

# The catalogue must not publish the core's assets a second time.
$registry="$run/Project/Saved/Cooked/Windows/Voyage/AssetRegistry.bin"
$dump="$run/catalogue-readback"
& "$EngineRoot/Engine/Binaries/Win64/UnrealEditor-Cmd.exe" $project -run=DumpAssetRegistry "-Path=$registry" "-OutDir=$dump" -PackageName -Tag -unattended -nop4 -nullrhi > "$run/catalogue.log"
if ($LASTEXITCODE) { throw "Registry readback failed. See $run/catalogue.log" }
$report=(Get-Content "$dump/*.txt") -join [Environment]::NewLine
$names=@([regex]::Matches($report,'(?m)^\s*(/\S+) : \d+ item\(s\)') | ForEach-Object { $_.Groups[1].Value })
if ((Compare-Object $packages $names -CaseSensitive) -or
    !$report.Contains("$definition.DA_Macro_HelloWorld, Macro") -or
    !$report.Contains("$definition.DA_Macro_HelloWorld, DA_Macro_HelloWorld") -or
    !$report.Contains("$action.BP_HelloWorld, /Script/Engine.BlueprintGeneratedClass'$action.BP_HelloWorld_C'")) {
    throw "Unexpected standalone catalogue. See $dump"
}
$mount='../../../Voyage/Mods/HelloMacroCatalogue/AssetRegistry.bin'
@{schemaVersion=1;files=@(@{source=$registry;mountPath=$mount})} | ConvertTo-Json -Depth 5 | Set-Content "$run/registry.json" -Encoding UTF8
$pak=& "$tools/New-VoyagePak.ps1" -Manifest "$run/registry.json" -OutputRoot "$run/registry-pak" -EngineRoot $EngineRoot
$result=New-VoyageModContainer -ModRoot $mod -Stage $cook.stage -OutputRoot "$run/package" -Packages $packages -ParserVersion UE5_8 -GameRoot $GameRoot -ContainerName HelloMacro -CompanionPak $pak.pakPath
$descriptor="$run/package/Mods/HelloMacroCatalogue/HelloMacroCatalogue.uplugin"
[IO.Directory]::CreateDirectory((Split-Path $descriptor)) | Out-Null
Copy-Item "$mod/Build/HelloMacroCatalogue.uplugin" $descriptor
$bundle=@{Container=$result.container;Archive="$run/HelloMacro-$version.zip";ContentPluginDescriptor=$descriptor}
$null=& "$tools/New-VoyageVortexArchive.ps1" @bundle
$sources=@($mod,"$tools/VoyageModPipeline.psm1","$tools/UnrealCookSupport")+@($inputs | ForEach-Object { "$sdk/$_" })
& "$tools/New-VoyageReleaseManifest.ps1" @bundle -ReleaseRoot $run -Mod HelloMacro -Version $version -SourcePath $sources -GameRoot $GameRoot -AllowDirtySource:$AllowDirtySource
foreach ($scratch in $result.stage,"$run/Project") {
    Remove-VoyageModScratch -ModRoot $mod -RunRoot $run -Path $scratch
}
