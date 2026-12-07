<# .SYNOPSIS
Check native component class replacement, inheritance, removal and failed-Apply recovery.
Creates isolated engine fixtures; does not install or modify a mod.
#>
[CmdletBinding()]
param([Parameter(Mandatory)][string]$OutputRoot,
      [string]$EngineRoot='P:/UnrealEngine/UE_5.8', [string]$PythonPath)
$ErrorActionPreference='Stop'
Set-StrictMode -Version Latest
Import-Module (Join-Path $PSScriptRoot '../unreal-coordination.psm1') -Force
if(-not $env:CODEX_UNREAL_QUEUE_LEASE){Invoke-UnrealQueueEntry -ScriptPath $PSCommandPath -Parameters $PSBoundParameters -Operation 'BPT native component class overrides';return}
$owner=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot '../../Tmp/BlueprintText')).TrimEnd('\')+'\'
$output=[IO.Path]::GetFullPath($OutputRoot)
if(-not $output.StartsWith($owner,[StringComparison]::OrdinalIgnoreCase) -or (Test-Path $output)){throw 'Use a fresh directory below Tmp/BlueprintText.'}
[void](New-Item -ItemType Directory (Join-Path $output 'Project'))
$project=Join-Path $output 'Project/ComponentOverrides.uproject'
'{"FileVersion":3,"EngineAssociation":"5.8"}' | Set-Content $project
if(-not $PythonPath){$PythonPath=Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'}
$fixture=Join-Path $PSScriptRoot 'Tests/NativeDefaults'
$script=Join-Path $fixture 'component_overrides_fixture.py'
& (Join-Path $PSScriptRoot '../Prepare-UnrealEditorSupport.ps1') -ProjectFile $project -PluginSource (Join-Path $fixture 'EditorSupport/NativeDefaultsFixture.uplugin') -EngineRoot $EngineRoot -OutputRoot (Join-Path $output 'native-support')
$tool=Join-Path $PSScriptRoot 'Invoke-BlueprintWorkspace.ps1'
& $tool -Action Prepare -ProjectFile $project -WorkspaceRoot (Join-Path $output 'prepare') -EngineRoot $EngineRoot -PythonPath $PythonPath
function Engine([string]$Stage){
    $env:BPT_OVERRIDE_STAGE=$Stage;$env:BPT_OVERRIDE_OUTPUT=$output
    & (Join-Path $EngineRoot 'Engine/Binaries/Win64/UnrealEditor-Cmd.exe') $project '-EnablePlugins=PythonScriptPlugin,EditorScriptingUtilities' '-DisablePlugins=BlueprintTextWorkspace' '-run=pythonscript' ('-script='+$script) '-unattended' '-nop4' '-nosplash' '-nullrhi' ('-abslog='+(Join-Path $output ($Stage+'-unreal.log'))) *> (Join-Path $output ($Stage+'.log'))
    if($LASTEXITCODE -ne 0){throw "Override $Stage check failed; see $output/$Stage.log"}
}
function Edit([string]$Workspace,[string]$Stage){
    & $PythonPath -B $script edit $Workspace $Stage
    if($LASTEXITCODE){throw "Cannot edit override fixture: $Stage"}
}
Engine 'create'
$base=Join-Path $output 'base'
& $tool -Action Export -ProjectFile $project -WorkspaceRoot $base -Asset '/Game/BP_OverrideBase' -EngineRoot $EngineRoot -PythonPath $PythonPath
Edit $base 'override'
& $tool -Action Apply -WorkspaceRoot $base -EngineRoot $EngineRoot -PythonPath $PythonPath
Engine 'check-override'
Engine 'check-override'
Engine 'create-child'
$child=Join-Path $output 'child'
& $tool -Action Export -ProjectFile $project -WorkspaceRoot $child -Asset '/Game/BP_OverrideChild' -EngineRoot $EngineRoot -PythonPath $PythonPath
Edit $child 'child'
& $tool -Action Apply -WorkspaceRoot $child -EngineRoot $EngineRoot -PythonPath $PythonPath
Engine 'check-child'
# Refresh the baseline after the independent ordinary editor save.
$check=Join-Path $output 'base-check'
& $tool -Action Export -ProjectFile $project -WorkspaceRoot $check -Asset '/Game/BP_OverrideBase' -EngineRoot $EngineRoot -PythonPath $PythonPath
$manifest=Get-Content (Join-Path $check 'workspace.json') -Raw | ConvertFrom-Json
$source=Join-Path $check $manifest.assets[0].source
$sourceText=[IO.File]::ReadAllText($source)
$asset=Join-Path $output 'Project/Content/BP_OverrideBase.uasset'
$assetBytes=[Convert]::ToBase64String([IO.File]::ReadAllBytes($asset))
Edit $check 'invalid'
$rejected=$false
try { & $tool -Action Apply -WorkspaceRoot $check -EngineRoot $EngineRoot -PythonPath $PythonPath } catch { $rejected=$true }
if(-not $rejected){throw 'Incompatible component class was accepted'}
$failure=Get-ChildItem (Join-Path $check '.workspace/runs') -Filter failure.json -Recurse | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if((Get-Content $failure.FullName -Raw | ConvertFrom-Json).error -notmatch 'Invalid native component class override'){throw 'Unexpected override rejection'}
if([Convert]::ToBase64String([IO.File]::ReadAllBytes($asset)) -cne $assetBytes){throw 'Rejected Apply changed the saved asset'}
[IO.File]::WriteAllText($source,$sourceText)
Edit $check 'remove'
& $tool -Action Apply -WorkspaceRoot $check -EngineRoot $EngineRoot -PythonPath $PythonPath
Engine 'check-removed'
@{status='passed';creation=$true;inheritance=$true;removal=$true;invalidClassRecovered=$true;workspace=$check;evidence=$output} | ConvertTo-Json | Set-Content (Join-Path $output 'result.json')
Get-Content (Join-Path $output 'result.json')
