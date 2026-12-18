[CmdletBinding()]
param(
    [string]$GameRoot = 'P:\SteamLibrary\steamapps\common\Voyage'
)

$ErrorActionPreference = 'Stop'
# Compatibility entry point for existing PowerShell callers.
$arguments = @('--resolve', '--game-root', $GameRoot)
$result = & python -B (Join-Path $PSScriptRoot 'new_voyage_mappings.py') @arguments
if ($LASTEXITCODE -ne 0) { throw 'Voyage Get-VoyageMappings failed.' }
$result | ConvertFrom-Json
