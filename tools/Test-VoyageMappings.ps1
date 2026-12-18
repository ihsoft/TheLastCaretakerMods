param(
    [Parameter(Mandatory = $true)]
    [string]$MappingsPath,

    [Parameter(Mandatory = $true)]
    [string]$ManifestPath,

    [string]$ExpectedSteamBuildId,

    [string[]]$RequiredNames = @(
        'EModuleResourceType',
        'VoyageInGameBoatWidget',
        'VoyageModuleSocketViewComponent',
        'Diesel'
    )
)

$ErrorActionPreference = 'Stop'
# Compatibility entry point for existing PowerShell callers.
$arguments = @('--validate', $MappingsPath, '--manifest', $ManifestPath)
if ($ExpectedSteamBuildId) { $arguments += @('--expected-build', $ExpectedSteamBuildId) }
foreach ($name in $RequiredNames) { $arguments += @('--required-name', $name) }
$result = & python -B (Join-Path $PSScriptRoot 'new_voyage_mappings.py') @arguments
if ($LASTEXITCODE -ne 0) { throw 'Voyage Test-VoyageMappings failed.' }
$result | ConvertFrom-Json
