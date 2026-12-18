[CmdletBinding()]
param(
    [string]$GameRoot = 'P:\SteamLibrary\steamapps\common\Voyage',

    [string]$DumperPath,

    [string]$OutputRoot,

    [ValidateRange(1, 4096)]
    [int]$Concurrency = 128,

    [ValidateRange(1, 3600)]
    [int]$ReflectionTimeoutSeconds = 180,

    [ValidateRange(0, 3600)]
    [int]$MinimumProcessAgeSeconds = 60,

    [ValidateRange(1, 20)]
    [int]$StableSampleCount = 3,

    [ValidateRange(1, 7200)]
    [int]$DumpTimeoutSeconds = 600,

    [ValidateRange(1, 60)]
    [int]$RetryIntervalSeconds = 3,

    [switch]$InstallForUAssetGUI,

    [switch]$PrimaryAssetsOnly
)

$ErrorActionPreference = 'Stop'
# Compatibility entry point for existing PowerShell callers.
$arguments = @('--game-root', $GameRoot)
# Accept old invocation signatures. Live-process options never select a fallback.
foreach ($option in 'DumperPath','Concurrency','ReflectionTimeoutSeconds','MinimumProcessAgeSeconds',
                     'StableSampleCount','DumpTimeoutSeconds','RetryIntervalSeconds') {
    if ($PSBoundParameters.ContainsKey($option)) {
        Write-Warning "$option does not apply to offline mapping generation."
    }
}
if ($OutputRoot) { $arguments += @('--output-root', $OutputRoot) }
if ($PrimaryAssetsOnly) { $arguments += '--primary-assets-only' }
if ($InstallForUAssetGUI) { $arguments += '--install-for-uassetgui' }
$result = & python -B (Join-Path $PSScriptRoot 'new_voyage_mappings.py') @arguments
if ($LASTEXITCODE -ne 0) { throw 'Voyage New-VoyageMappings failed.' }
$result | ConvertFrom-Json
