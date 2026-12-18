param(
    [string]$SourceRoot = (Join-Path $PSScriptRoot '..\.tools\jmap'),

    [string]$CargoHome = 'R:\Codex\ToolCache\rust-retoc-master\cargo',

    [string]$RustupHome = 'R:\Codex\ToolCache\rust-retoc-master\rustup',

    [Parameter(Mandatory = $true)]
    [string]$OutputRoot
)

$ErrorActionPreference = 'Stop'
# Compatibility entry point for existing PowerShell callers.
$arguments = @('--source-root', $SourceRoot, '--output-root', $OutputRoot,
               '--cargo-home', $CargoHome, '--rustup-home', $RustupHome)
$result = & python -B (Join-Path $PSScriptRoot 'build_jmap.py') @arguments
if ($LASTEXITCODE -ne 0) { throw 'Voyage Build-JmapVoyageMappingsDumper failed.' }
$result | ConvertFrom-Json
