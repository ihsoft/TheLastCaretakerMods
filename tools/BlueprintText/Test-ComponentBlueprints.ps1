<#
.SYNOPSIS
Check ActorComponent, SceneComponent and WidgetComponent Blueprint round trips.
Creates an isolated project below Tmp/BlueprintText and uses the shared Unreal queue.
#>
[CmdletBinding()]
param([Parameter(Mandatory)][string]$OutputRoot,
      [string]$EngineRoot='P:/UnrealEngine/UE_5.8', [string]$PythonPath)
$ErrorActionPreference='Stop'
if(-not $PythonPath){$PythonPath=Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'}
& $PythonPath -B (Join-Path $PSScriptRoot 'component_blueprint_acceptance.py') --output $OutputRoot --engine $EngineRoot
if($LASTEXITCODE){throw 'Component Blueprint acceptance failed; inspect its output directory.'}
