param(
    [string]$SourceRoot = (Join-Path $PSScriptRoot '..\.tools\jmap'),

    [string]$OutputPath = (Join-Path $PSScriptRoot '..\.tools\bin\jmap_dumper.exe')
)

$ErrorActionPreference = 'Stop'
# Compatibility entry point for existing PowerShell callers.
$arguments = @('--source-root', $SourceRoot, '--output-path', $OutputPath)
$result = & python -B (Join-Path $PSScriptRoot 'build_jmap.py') @arguments
if ($LASTEXITCODE -ne 0) { throw 'Voyage Publish-JmapBinary failed.' }
$result | ConvertFrom-Json
