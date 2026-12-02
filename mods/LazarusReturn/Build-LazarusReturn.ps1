[CmdletBinding()]
param(
    [string]$OutputRoot,
    [string]$GameRoot = 'P:/SteamLibrary/steamapps/common/Voyage',
    [string]$EngineRoot = 'P:/UnrealEngine/UE_5.8',
    [switch]$IgnorePinnedGameVersion,
    [switch]$AllowDirtySource
)
$ErrorActionPreference = 'Stop'
$tools = (Resolve-Path "$PSScriptRoot/../../tools").Path
if (-not $env:CODEX_UNREAL_QUEUE_LEASE) {
    Import-Module "$tools/unreal-coordination.psm1"
    Invoke-UnrealQueueEntry -ScriptPath $PSCommandPath -Parameters $PSBoundParameters -Operation 'Build Lazarus Return'
    return
}
Import-Module "$tools/VoyageModPipeline.psm1"
$run = New-VoyageModRun -ModRoot $PSScriptRoot -OutputRoot $OutputRoot
$game = & "$tools/Get-VoyageBuildFingerprint.ps1" -GameRoot $GameRoot | ConvertFrom-Json
$gate = & "$tools/Assert-VoyageModGameBuild.ps1" -ModRoot $PSScriptRoot -ActualSteamBuildId $game.steam.buildId -IgnorePinnedGameVersion:$IgnorePinnedGameVersion
$project = New-VoyageModProjectCopy -ModRoot $PSScriptRoot -Destination "$run/Project"
$entry = '/Game/Mods/LazarusReturn/ModActor'
$cook = Invoke-VoyageModCook -ModRoot $PSScriptRoot -ProjectFile $project -EngineRoot $EngineRoot -GameRoot $GameRoot -OutputRoot $run -Packages @($entry) -TaggedPackages @($entry) -ParserVersion UE5_8
$published = (Get-Content "$PSScriptRoot/version.txt" -Raw).Trim()
if ($published -cnotmatch '^(0|[1-9][0-9]*)$') { throw 'Invalid published version.' }
$version = 'V' + (1 + [int]$published)
$archive = "$run/LazarusReturn-$version.zip"
& "$tools/New-VoyageVortexArchive.ps1" -Container $cook.container -Archive $archive -LogicMods | Out-Null
$release = & "$tools/New-VoyageReleaseManifest.ps1" -ReleaseRoot $run -Mod LazarusReturn -Version $version -Archive $archive -Container $cook.container -SourcePath $PSScriptRoot -LogicMods -AllowDirtySource:$AllowDirtySource -GameRoot $GameRoot
foreach ($scratch in @($cook.stage, "$run/Project")) {
    Remove-VoyageModScratch -ModRoot $PSScriptRoot -RunRoot $run -Path $scratch
}
[pscustomobject]@{ archive=$archive; manifest=$release.manifestPath; gameBuild=$gate; entry=$entry; runtimeTested=$false } | ConvertTo-Json
