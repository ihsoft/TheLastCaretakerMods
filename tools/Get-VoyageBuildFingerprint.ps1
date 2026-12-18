param(
    [string]$GameRoot = 'P:\SteamLibrary\steamapps\common\Voyage',
    [string]$OutputPath
)

$ErrorActionPreference = 'Stop'
$arguments = @('--fingerprint', '--game-root', $GameRoot)
if ($OutputPath) { $arguments += @('--output-path', $OutputPath) }
$result = & python -B (Join-Path $PSScriptRoot 'new_voyage_mappings.py') @arguments
if ($LASTEXITCODE -ne 0) { throw 'Voyage installation check failed.' }
$result
