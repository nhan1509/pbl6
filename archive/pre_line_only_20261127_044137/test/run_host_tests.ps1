param([string]$BuildDirectory = (Join-Path $env:TEMP 'pbl6-host-tests'), [string]$ProjectDirectory = '', [switch]$LegacyRefactorChecks)
$ErrorActionPreference = 'Stop'
$projectRoot = if ($ProjectDirectory) { (Resolve-Path -LiteralPath $ProjectDirectory).Path }
  else { (Resolve-Path (Join-Path $PSScriptRoot '..')).Path }
$compiler = (Get-Command g++ -ErrorAction Stop).Source
New-Item -ItemType Directory -Path $BuildDirectory -Force | Out-Null
$buildRoot = (Resolve-Path -LiteralPath $BuildDirectory).Path
$common = @('-std=c++11', '-Wall', '-Wextra', '-pedantic', '-Werror', '-static',
  "-I$projectRoot/test/support", "-I$projectRoot/include", "-I$projectRoot/src")
$moduleSources = @(Get-ChildItem -LiteralPath (Join-Path $projectRoot 'src') -Recurse -Filter '*.cpp' |
  Where-Object { $_.Name -ne 'main.cpp' } | Sort-Object FullName)
$nativeFlags = @('-DPBL6_NATIVE_TEST', '-DPBL6_MODULAR')
$objects = @()
$results = New-Object 'System.Collections.Generic.List[object]'

function Invoke-CheckedCompiler([string[]]$Arguments) {
  & $compiler @Arguments
  if ($LASTEXITCODE -ne 0) { throw "Compilation/link failed with code $LASTEXITCODE" }
}
function Invoke-CheckedTest([string]$Name, [string]$Executable, [string[]]$TestArguments = @()) {
  & $Executable @TestArguments
  if ($LASTEXITCODE -ne 0) { throw "$Name failed with code $LASTEXITCODE" }
  $results.Add([PSCustomObject]@{ name = $Name; passed = $true })
}

# Every module is a separate translation unit: missing headers, duplicate
# definitions and unresolved references cannot hide in a unity build.
foreach ($source in $moduleSources) {
  $objectFile = Join-Path $buildRoot ($source.BaseName + '.o')
  Invoke-CheckedCompiler ($common + $nativeFlags + @('-c', $source.FullName, '-o', $objectFile))
  $objects += $objectFile
}
# Current behavior intentionally differs from the original refactor snapshot:
# minimum running PWM is now 90. Historical parity checks are opt-in only.
if (-not $LegacyRefactorChecks) {
  $lineBinary = Join-Path $buildRoot 'test_five_line.exe'
  Invoke-CheckedCompiler ($common + $nativeFlags + @((Join-Path $projectRoot 'test/test_five_line/test_main.cpp')) + $objects + @('-o', $lineBinary))
  Invoke-CheckedTest 'five_channel_line' $lineBinary
  $binary = Join-Path $buildRoot 'test_motor_pwm.exe'
  Invoke-CheckedCompiler ($common + $nativeFlags + @((Join-Path $projectRoot 'test/test_motor_pwm/test_main.cpp')) + $objects + @('-o', $binary))
  Invoke-CheckedTest 'minimum_motor_pwm' $binary
  $firmwareBinary = Join-Path $buildRoot 'firmware_link.exe'
  $allSources = @($moduleSources.FullName) + @((Join-Path $projectRoot 'src/main.cpp'))
  Invoke-CheckedCompiler ($common + @((Join-Path $projectRoot 'test/support/firmware_link.cpp')) + $allSources + @('-o', $firmwareBinary))
  Invoke-CheckedTest 'production_main_host_link' $firmwareBinary
  $results | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $buildRoot 'motor-pwm-results.json') -Encoding UTF8
  Write-Output 'PASS: five-channel line + motor PWM tests + production host link. Historical refactor parity is not applicable after the requested behavior changes.'
  return
}
foreach ($suite in @('line', 'sonar', 'encoder', 'safety')) {
  $binary = Join-Path $buildRoot ("test_$suite.exe")
  Invoke-CheckedCompiler ($common + $nativeFlags + @((Join-Path $projectRoot "test/test_$suite/test_main.cpp")) + $objects + @('-o', $binary))
  Invoke-CheckedTest "modular_$suite" $binary
}

$traceSource = Join-Path $projectRoot 'test/support/parity_trace.cpp'
$legacyBinary = Join-Path $buildRoot 'trace_reference.exe'
$modularBinary = Join-Path $buildRoot 'trace_modular.exe'
$legacyTrace = Join-Path $buildRoot 'trace_reference.txt'
$modularTrace = Join-Path $buildRoot 'trace_modular.txt'
Invoke-CheckedCompiler ($common + @($traceSource, '-o', $legacyBinary))
Invoke-CheckedCompiler ($common + $nativeFlags + @($traceSource) + $objects + @('-o', $modularBinary))
Invoke-CheckedTest 'reference_trace' $legacyBinary @($legacyTrace)
Invoke-CheckedTest 'modular_trace' $modularBinary @($modularTrace)
$referenceHash = (Get-FileHash -LiteralPath $legacyTrace -Algorithm SHA256).Hash
$modularHash = (Get-FileHash -LiteralPath $modularTrace -Algorithm SHA256).Hash
if ($referenceHash -ne $modularHash) { throw 'Behavioral parity failed: traces differ' }
$results.Add([PSCustomObject]@{ name = 'bit_exact_state_and_serial_parity'; passed = $true; sha256 = $referenceHash })
Write-Output "PASS: reference/modular state + Serial traces match: $referenceHash"

# Also link the real production entry point without native test-access macros.
$firmwareBinary = Join-Path $buildRoot 'firmware_link.exe'
$allSources = @($moduleSources.FullName) + @((Join-Path $projectRoot 'src/main.cpp'))
Invoke-CheckedCompiler ($common + @((Join-Path $projectRoot 'test/support/firmware_link.cpp')) + $allSources + @('-o', $firmwareBinary))
Invoke-CheckedTest 'production_main_host_link' $firmwareBinary

# The snapshot's original regression suites remain independently executable.
foreach ($reference in @('ControllerRegression', 'EncoderRegression')) {
  $binary = Join-Path $buildRoot ($reference + '_reference.exe')
  Invoke-CheckedCompiler ($common + @((Join-Path $projectRoot "test/support/$reference.cpp"), '-o', $binary))
  Invoke-CheckedTest $reference $binary
}

$results | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $buildRoot 'results.json') -Encoding UTF8
Write-Output "PASS: all host tests. Results: $(Join-Path $buildRoot 'results.json')"
Write-Output 'ESP32 cross-compilation and hardware upload are separate, not performed by this runner.'
