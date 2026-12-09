[CmdletBinding()]
param(
    [switch]$KeepArtifacts
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

$repositoryRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..\..\..\..')).Path
$testParent = Join-Path $repositoryRoot 'Tmp\tests\voyage-mod-settings'
$testRoot = Join-Path $testParent ([Guid]::NewGuid().ToString('N'))
Import-Module (Join-Path $PSScriptRoot 'VoyageModSettings.psm1') -Force
$checks = [Collections.Generic.List[object]]::new()
$testPassed = $false
$utf8NoBom = [Text.UTF8Encoding]::new($false)

function Add-Check {
    param([string]$Name, [bool]$Passed, [string]$Evidence)
    $checks.Add([pscustomobject][ordered]@{
        name = $Name
        passed = $Passed
        evidence = $Evidence
    })
    if (-not $Passed) { throw "Check failed: $Name. $Evidence" }
}

function Write-TextFile {
    param([string]$Path, [string]$Text, [Text.Encoding]$Encoding = $script:utf8NoBom)
    [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($Path))
    [IO.File]::WriteAllText($Path, $Text, $Encoding)
}

function New-CasePath([string]$Name) {
    $path = Join-Path $testRoot $Name
    [void][IO.Directory]::CreateDirectory($path)
    return $path
}

function Invoke-SchemaCase {
    param([string]$Name, [string]$Schema, [string]$Ini)
    $case = New-CasePath $Name
    $schemaPath = Join-Path $case 'settings.json'
    $iniPath = Join-Path $case 'default.ini'
    Write-TextFile $schemaPath $Schema
    Write-TextFile $iniPath $Ini
    Read-VoyageModSettingsSchema -SchemaPath $schemaPath -DefaultIniPath $iniPath
}

function Assert-SchemaRejected {
    param([string]$Name, [string]$Schema, [string]$Ini, [string]$Pattern)
    try {
        [void](Invoke-SchemaCase $Name $Schema $Ini)
    }
    catch {
        if ($_.Exception.Message -notmatch $Pattern) { throw }
        Add-Check $Name $true $_.Exception.Message
        return
    }
    throw "Expected schema rejection did not occur: $Name ($Pattern)"
}

function Schema([string]$SettingsJson) {
    return '{"schemaVersion":2,"settings":[' + $SettingsJson + ']}'
}

[void][IO.Directory]::CreateDirectory($testRoot)

try {
    $basicSchema = Schema '{"id":"OnlyValue","type":"number","default":1}'
    $basic = Invoke-SchemaCase 'single-setting' $basicSchema "OnlyValue=2`r`n"
    Add-Check 'minimal-setting-defaulted-identities' `
        ($basic.Key -ceq 'OnlyValue' -and $basic.RuntimeName -ceq 'OnlyValue' -and $basic.IniValue -eq 2) `
        'Single setting uses its ID for both names and reads the shipped value.'

    $rangeSettings = @(
        '{"id":"Lower","type":"number","default":-2,"minimum":-3}',
        '{"id":"Upper","type":"number","default":2,"maximum":3}',
        '{"id":"Free","type":"number","default":-1.25e2}',
        '{"id":"FloatValue","type":"number","default":1.5,"storage":"float","minimum":-2,"maximum":2}',
        '{"id":"Enabled","type":"boolean","default":false}'
    ) -join ','
    $rangeIni = "Lower=-3`nUpper=+3`nFree=-1.25e2`nFloatValue=+1.5`nEnabled=TrUe`n"
    $ranges = Invoke-SchemaCase 'range-forms' (Schema $rangeSettings) $rangeIni
    Add-Check 'optional-bounds-signed-exponent-boolean' `
        ($ranges.Count -eq 5 -and $ranges[0].Minimum -eq -3 -and $ranges[1].Maximum -eq 3 -and
            $ranges[2].IniValue -eq -125 -and $ranges[3].Storage -eq 'float' -and $ranges[4].IniValue -eq $true) `
        'Validated bounds, storage and typed INI values.'

    $zero = Invoke-SchemaCase 'exponent-zero' `
        (Schema '{"id":"Zero","type":"number","default":0}') "Zero=0e-9`n"
    Add-Check 'exponent-zero-valid' ($zero.IniValue -eq 0) '0e-9 accepted as exact zero.'

    $differentDefaults = Invoke-SchemaCase 'schema-ini-defaults-independent' `
        (Schema '{"id":"Mode","type":"string","default":"schema # = \"quoted\" \\ path"}') `
        ('Mode="ini # = \"quoted\" \\ path" # outside comment' + "`n")
    Add-Check 'schema-and-ini-values-independent' `
        ($differentDefaults.DefaultValue -ceq 'schema # = "quoted" \ path' -and
            $differentDefaults.IniValue -ceq 'ini # = "quoted" \ path') `
        'Schema fallback and shipped value are decoded independently.'

    $stringCases = Invoke-SchemaCase 'string-values' `
        (Schema (@(
            '{"id":"Complex","type":"string","default":"a#b=c"}',
            '{"id":"Escaped","type":"string","default":"say \"hi\" at c:\\tmp"}',
            '{"id":"Empty","type":"string","default":""}'
        ) -join ',')) `
        ((@('Complex="a#b=c" # comment','Escaped="say \"hi\" at c:\\tmp"','Empty=""') -join "`n") + "`n")
    Add-Check 'strings-hash-equals-escapes-empty' `
        ($stringCases.Count -eq 3 -and $stringCases[0].IniValue -ceq 'a#b=c' -and
            $stringCases[1].IniValue -ceq 'say "hi" at c:\tmp' -and $stringCases[2].IniValue -ceq '') `
        'Quoted strings preserve delimiters, escapes and empty values.'

    $duplicateRuntimeSchema = Schema (@(
        '{"id":"One","runtimeName":"Shared","type":"boolean","default":true}',
        '{"id":"Two","runtimeName":"shared","type":"boolean","default":false}'
    ) -join ',')
    Assert-SchemaRejected 'runtime-name-case-insensitive-unique' $duplicateRuntimeSchema `
        "One=true`nTwo=false`n" 'Duplicate runtimeName'
    Assert-SchemaRejected 'schema-version-required' `
        '{"settings":[{"id":"Value","type":"number","default":1}]}' `
        "Value=1`n" 'schemaVersion|expected 2|property.*cannot be found'
    Assert-SchemaRejected 'schema-version-two-required' `
        '{"schemaVersion":1,"settings":[{"id":"Value","type":"number","default":1}]}' `
        "Value=1`n" 'expected 2'

    foreach ($case in @(
        @{ Name='numeric-default-null'; Setting='{"id":"Value","type":"number","default":null}'; Ini="Value=1`n"; Pattern='JSON number' },
        @{ Name='numeric-default-boolean'; Setting='{"id":"Value","type":"number","default":true}'; Ini="Value=1`n"; Pattern='JSON number' },
        @{ Name='numeric-default-string'; Setting='{"id":"Value","type":"number","default":"1"}'; Ini="Value=1`n"; Pattern='JSON number' },
        @{ Name='number-missing-default'; Setting='{"id":"Value","type":"number"}'; Ini="Value=1`n"; Pattern='Missing property.*default' },
        @{ Name='boolean-default-number'; Setting='{"id":"Value","type":"boolean","default":1}'; Ini="Value=true`n"; Pattern='JSON true/false' },
        @{ Name='string-default-boolean'; Setting='{"id":"Value","type":"string","default":false}'; Ini='Value="x"'; Pattern='JSON string' },
        @{ Name='minimum-null'; Setting='{"id":"Value","type":"number","default":1,"minimum":null}'; Ini="Value=1`n"; Pattern='minimum must be a JSON number' },
        @{ Name='maximum-boolean'; Setting='{"id":"Value","type":"number","default":1,"maximum":true}'; Ini="Value=1`n"; Pattern='maximum must be a JSON number' },
        @{ Name='minimum-string'; Setting='{"id":"Value","type":"number","default":1,"minimum":"0"}'; Ini="Value=1`n"; Pattern='minimum must be a JSON number' },
        @{ Name='bad-range'; Setting='{"id":"Value","type":"number","default":1,"minimum":2,"maximum":1}'; Ini="Value=1`n"; Pattern='Invalid numeric range' },
        @{ Name='schema-default-outside-range'; Setting='{"id":"Value","type":"number","default":4,"maximum":3}'; Ini="Value=2`n"; Pattern='above maximum' },
        @{ Name='ini-outside-range'; Setting='{"id":"Value","type":"number","default":2,"maximum":3}'; Ini="Value=4`n"; Pattern='above maximum' },
        @{ Name='double-underflow'; Setting='{"id":"Value","type":"number","default":0}'; Ini="Value=1e-9999`n"; Pattern='underflows double' },
        @{ Name='double-overflow'; Setting='{"id":"Value","type":"number","default":0}'; Ini="Value=1e9999`n"; Pattern='Non-finite' },
        @{ Name='float-overflow'; Setting='{"id":"Value","type":"number","default":1,"storage":"float"}'; Ini="Value=3.5e38`n"; Pattern='not representable as float' },
        @{ Name='float-underflow'; Setting='{"id":"Value","type":"number","default":1,"storage":"float"}'; Ini="Value=1e-46`n"; Pattern='underflows float' },
        @{ Name='float-stored-below-min'; Setting='{"id":"Value","type":"number","default":1,"storage":"float","minimum":0.100000003}'; Ini="Value=0.100000003`n"; Pattern='Stored float is below minimum' },
        @{ Name='unknown-ini-key'; Setting='{"id":"Value","type":"number","default":1}'; Ini="Value=1`nOther=2`n"; Pattern='missing from schema' },
        @{ Name='missing-ini-key'; Setting='{"id":"Value","type":"number","default":1}'; Ini="Other=1`n"; Pattern='missing from default INI' },
        @{ Name='case-sensitive-key'; Setting='{"id":"Value","type":"number","default":1}'; Ini="value=1`n"; Pattern='missing from default INI' },
        @{ Name='duplicate-ini-key'; Setting='{"id":"Value","type":"number","default":1}'; Ini="Value=1`nValue=2`n"; Pattern='Duplicate default INI key' },
        @{ Name='semicolon-not-comment'; Setting='{"id":"Value","type":"boolean","default":true}'; Ini="Value=true ; false`n"; Pattern='Invalid boolean' },
        @{ Name='unquoted-string'; Setting='{"id":"Value","type":"string","default":"x"}'; Ini="Value=x`n"; Pattern='Invalid quoted string' },
        @{ Name='unterminated-string'; Setting='{"id":"Value","type":"string","default":"x"}'; Ini='Value="x'; Pattern='Unterminated quoted value' },
        @{ Name='bad-string-escape'; Setting='{"id":"Value","type":"string","default":"x"}'; Ini='Value="x\q"'; Pattern='Invalid string escape' },
        @{ Name='string-trailing-junk'; Setting='{"id":"Value","type":"string","default":"x"}'; Ini='Value="x" junk'; Pattern='Invalid quoted string|Unescaped quote' },
        @{ Name='number-trailing-junk'; Setting='{"id":"Value","type":"number","default":1}'; Ini="Value=1 junk`n"; Pattern='Invalid numeric value' }
    )) {
        Assert-SchemaRejected $case.Name (Schema $case.Setting) $case.Ini $case.Pattern
    }

    $testPassed = $true
    [pscustomobject][ordered]@{
        status = 'passed'
        checks = $checks.Count
        testRoot = $testRoot
    }
}
finally {
    if ($testPassed -and -not $KeepArtifacts -and (Test-Path -LiteralPath $testRoot)) {
        $resolvedTestParent = [IO.Path]::GetFullPath($testParent).TrimEnd(
            [IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar) +
            [IO.Path]::DirectorySeparatorChar
        $resolvedTestRoot = (Resolve-Path -LiteralPath $testRoot).Path
        $testLeaf = [IO.Path]::GetFileName($resolvedTestRoot.TrimEnd(
                [IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar))
        if (-not $resolvedTestRoot.StartsWith($resolvedTestParent,
                [StringComparison]::OrdinalIgnoreCase) -or
            $testLeaf -cnotmatch '^[0-9a-f]{32}$') {
            throw "Unsafe test cleanup target: $resolvedTestRoot"
        }
        Remove-Item -LiteralPath $resolvedTestRoot -Recurse -Force
    }
}
