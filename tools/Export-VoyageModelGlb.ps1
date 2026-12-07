[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$Asset,
    [Parameter(Mandatory = $true)][string]$OutputPath,
    [ValidateSet('PbrApproximation', 'BakeReconstructed')][string]$MaterialMode,
    [ValidateSet('Ordinary', 'Nanite')][string]$GeometryMode = 'Ordinary',
    [string]$GameRoot = 'P:\SteamLibrary\steamapps\common\Voyage',
    [string]$ProjectFile,
    [string]$ModRoot,
    [string[]]$AdditionalProjectPackages = @(),
    [string]$ModContainer,
    [string]$EngineRoot = 'P:\UnrealEngine\UE_5.8'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if ([string]::IsNullOrWhiteSpace($MaterialMode)) {
    throw 'Choose -MaterialMode PbrApproximation or BakeReconstructed. The caller must ask which material representation is wanted when it was not specified.'
}
$repo = [IO.Path]::GetFullPath((Join-Path $PSScriptRoot '..'))
if ($Asset -notmatch '^/(Game|Engine|[A-Za-z0-9_]+)/[A-Za-z0-9_ /-]+$' -or $Asset.Trim() -cne $Asset) {
    throw 'Asset must be one exact virtual StaticMesh or Blueprint package path, without .uasset, object suffix, wildcard or traversal.'
}
if ($ProjectFile -and $ModContainer) { throw 'Choose either -ProjectFile or -ModContainer.' }
if (($ProjectFile -and -not $ModRoot) -or (-not $ProjectFile -and ($ModRoot -or $AdditionalProjectPackages.Count))) {
    throw '-ProjectFile requires -ModRoot; -ModRoot and -AdditionalProjectPackages require -ProjectFile.'
}
foreach ($package in $AdditionalProjectPackages) {
    if ($package -notmatch '^/Game/[A-Za-z0-9_ /-]+$' -or $package.Trim() -cne $package) {
        throw "Invalid additional project package: $package"
    }
}
$output = [IO.Path]::GetFullPath($OutputPath)
$artifacts = [IO.Path]::GetFullPath((Join-Path $repo 'artifacts')) + [IO.Path]::DirectorySeparatorChar
$temporary = [IO.Path]::GetFullPath((Join-Path $repo 'Tmp')) + [IO.Path]::DirectorySeparatorChar
$supportedRoot = $output.StartsWith($temporary, [StringComparison]::OrdinalIgnoreCase) -or
    $output.StartsWith($artifacts, [StringComparison]::OrdinalIgnoreCase)
if (-not $supportedRoot -or [IO.Path]::GetExtension($output) -ine '.glb') {
    throw 'GLB output must be a fresh .glb path below repository Tmp, or below artifacts only when retention was explicitly justified.'
}
$evidence = $output + '.evidence'
if ((Test-Path -LiteralPath $output) -or (Test-Path -LiteralPath $evidence)) { throw 'Output/evidence already exists; choose a new output path.' }
$bundle = Join-Path $repo '.tools\bin\VoyageModelExporter'
$manifestFile = Join-Path $bundle 'publish-manifest.json'
if (-not (Test-Path -LiteralPath $manifestFile)) { throw 'Publish once with tools/VoyageModelExporter/Publish.ps1; normal export never builds tools.' }
$manifest = Get-Content -LiteralPath $manifestFile -Raw | ConvertFrom-Json
if ($manifest.kind -cne 'VoyageModelExporter') { throw 'Unexpected model exporter interface.' }
foreach ($file in $manifest.files) {
    if (-not (Test-Path -LiteralPath (Join-Path $bundle $file.path) -PathType Leaf)) { throw "Exporter bundle file is missing: $($file.path)" }
}
[void](New-Item -ItemType Directory -Path $evidence)
$fingerprintPath = Join-Path $evidence 'fingerprint.json'
$fingerprintText = (& (Join-Path $PSScriptRoot 'Get-VoyageBuildFingerprint.ps1') -GameRoot $GameRoot -OutputPath $fingerprintPath) -join [Environment]::NewLine
$fingerprint = $fingerprintText | ConvertFrom-Json
$mapping = & (Join-Path $PSScriptRoot 'Get-VoyageMappings.ps1') -GameRoot $GameRoot
if ($mapping.engineVersion -ne '5.8' -or $mapping.steamBuildId -cne $fingerprint.steam.buildId) { throw 'Unsupported/mismatched game mapping.' }
$selectedContainer = $null
if ($ProjectFile) {
    $modPath = (Resolve-Path -LiteralPath $ModRoot).Path
    $projectPath = (Resolve-Path -LiteralPath $ProjectFile).Path
    $maintainedProject = [IO.Path]::GetFullPath((Join-Path $modPath 'Project/Voyage.uproject'))
    if (-not $projectPath.Equals($maintainedProject, [StringComparison]::OrdinalIgnoreCase)) {
        throw "ProjectFile must select the maintained project of ModRoot: $maintainedProject"
    }
    $packages = @($Asset) + @($AdditionalProjectPackages)
    if (@($packages | Sort-Object -Unique).Count -ne $packages.Count) { throw 'Duplicate project package.' }
    Import-Module (Join-Path $PSScriptRoot 'VoyageModPipeline.psm1')
    $cookRoot = Join-Path $evidence 'project-cook'
    [IO.Directory]::CreateDirectory($cookRoot) | Out-Null
    $projectCopy = New-VoyageModProjectCopy -ModRoot $modPath -Destination (Join-Path $cookRoot 'Project')
    $cooked = Invoke-VoyageModCookAssets -ModRoot $modPath -ProjectFile $projectCopy `
        -EngineRoot $EngineRoot -OutputRoot $cookRoot -Packages $packages
    $packed = New-VoyageModContainer -ModRoot $modPath -Stage $cooked.stage `
        -OutputRoot (Join-Path $evidence 'project-container') -Packages $packages `
        -ParserVersion 'UE5_8' -GameRoot $GameRoot -ContainerName 'VoyageModelPreview_P'
    $selectedContainer = $packed.container
} elseif ($ModContainer) {
    $selectedContainer = (Resolve-Path -LiteralPath $ModContainer).Path
}
$requestPath = Join-Path $evidence 'request.json'
$request = [ordered]@{
    output = $output
    asset = $Asset
    materialMode = $MaterialMode
    geometryMode = $GeometryMode
    modContainerPath = $selectedContainer
    fingerprintPath = $fingerprintPath
    mappingPath = $mapping.mappingsPath
    mappingManifestPath = $mapping.manifestPath
}
[IO.File]::WriteAllText($requestPath, ($request | ConvertTo-Json -Depth 5))
Copy-Item -LiteralPath $manifestFile -Destination (Join-Path $evidence 'tool-manifest.json')
$log = Join-Path $evidence 'export.log'
$start = New-Object Diagnostics.ProcessStartInfo
$start.FileName = Join-Path $bundle 'VoyageModelExporter.exe'
$start.Arguments = '"' + $requestPath + '"'
$start.UseShellExecute = $false
$start.CreateNoWindow = $true
$start.RedirectStandardOutput = $true
$start.RedirectStandardError = $true
$process = [Diagnostics.Process]::Start($start)
$stdout = $process.StandardOutput.ReadToEndAsync()
$stderr = $process.StandardError.ReadToEndAsync()
$process.WaitForExit()
$exitCode = $process.ExitCode
$outputText = $stdout.Result
[IO.File]::WriteAllText($log, ($outputText + [Environment]::NewLine + $stderr.Result))
$process.Dispose()
if ($exitCode -ne 0) { throw "Model export failed (exit $exitCode); evidence: $log" }
$lastLine = @($outputText -split '\r?\n' | Where-Object { $_.Trim() })[-1]
$result = $lastLine | ConvertFrom-Json
if ($result.glbPath -cne $output -or $result.geometryMode -cne $GeometryMode -or
    -not (Test-Path -LiteralPath $output -PathType Leaf) -or
    (Get-Item -LiteralPath $output).Length -lt 1) {
    throw 'Export result/readback mismatch.'
}
$lastLine
