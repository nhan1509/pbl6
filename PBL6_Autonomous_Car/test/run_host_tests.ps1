param([string]$ProjectDirectory = '', [string]$BuildDirectory = (Join-Path $env:TEMP 'pbl6-line-only-tests'))
$ErrorActionPreference = 'Stop'
$projectRoot = if ($ProjectDirectory) { (Resolve-Path -LiteralPath $ProjectDirectory).Path } else { (Resolve-Path (Join-Path $PSScriptRoot '..')).Path }
$compiler = (Get-Command g++ -ErrorAction Stop).Source
New-Item -ItemType Directory -Path $BuildDirectory -Force | Out-Null
$buildRoot = (Resolve-Path -LiteralPath $BuildDirectory).Path
$flags = @('-std=c++11','-Wall','-Wextra','-pedantic','-Werror','-static',"-I$projectRoot/test/support","-I$projectRoot/include","-I$projectRoot/src")
$object = Join-Path $buildRoot 'LineFollower.o'
& $compiler @flags -c (Join-Path $projectRoot 'src/LineFollower.cpp') -o $object
if ($LASTEXITCODE -ne 0) { throw 'Controller compilation failed' }
foreach ($suite in @('test_line_only','firmware_link')) {
  $binary = Join-Path $buildRoot ($suite + '.exe')
  $sources = @((Join-Path $projectRoot "test/$suite.cpp"), $object)
  if ($suite -eq 'firmware_link') { $sources += (Join-Path $projectRoot 'src/main.cpp') }
  & $compiler @flags @sources -o $binary
  if ($LASTEXITCODE -ne 0) { throw "Link failed: $suite" }
  & $binary
  if ($LASTEXITCODE -ne 0) { throw "Test failed: $suite" }
}
$sketchBinary = Join-Path $buildRoot 'sketch_link.exe'
$sketchPath = Join-Path $projectRoot '../esp32_line_3sensor_ultrasonic_avoid/esp32_line_3sensor_ultrasonic_avoid.ino'
& $compiler @flags -x c++ (Join-Path $projectRoot 'test/firmware_link.cpp') $sketchPath -o $sketchBinary
if ($LASTEXITCODE -ne 0) { throw 'Compatibility sketch host link failed' }
& $sketchBinary
if ($LASTEXITCODE -ne 0) { throw 'Compatibility sketch host test failed' }
Write-Output 'PASS: four-sensor geometry/controller, production entry and compatibility sketch. ESP32 hardware behavior requires a separate vehicle test.'
