param([Parameter(Mandatory=$true)][ValidatePattern('^COM[0-9]+$')][string]$Port)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
$buildPython = Join-Path $projectRoot 'build\esp32-build-tools\Scripts\python.exe'
$flashPython = Join-Path $projectRoot 'build\platformio-core\penv\Scripts\python.exe'
$env:PLATFORMIO_CORE_DIR = Join-Path $projectRoot 'build\platformio-core'
if (-not (Test-Path -LiteralPath $buildPython) -or -not (Test-Path -LiteralPath $flashPython)) {
    throw 'Missing local build tools. Read firmware/esp32_pi/README.md.'
}
$portsJson = & $buildPython -c 'import json; from serial.tools import list_ports; print(json.dumps([dict(port=p.device,vid=p.vid,pid=p.pid) for p in list_ports.comports()]))'
if ($LASTEXITCODE -ne 0) { throw 'Cannot enumerate USB serial ports.' }
$selected = @($portsJson | ConvertFrom-Json) | Where-Object { $_.port -eq $Port }
if (-not $selected -or $selected.vid -ne 0x10C4 -or $selected.pid -ne 0xEA60) {
    throw 'Selected port is not the expected Silicon Labs CP2102 ESP32 bridge. No firmware written.'
}
Write-Host 'Build firmware first. Motor power must be disconnected; Pi program and Serial Monitor must be stopped.'
& $buildPython -m platformio run -d $PSScriptRoot -e esp32devkit_v1
if ($LASTEXITCODE -ne 0) { throw 'Build failed. No firmware written.' }
$backupRoot = Join-Path $projectRoot 'build\esp32-backups'
New-Item -ItemType Directory -Path $backupRoot -Force | Out-Null
$backup = Join-Path $backupRoot ('esp32-' + $Port + '-' + (Get-Date -Format 'yyyyMMdd-HHmmss') + '.bin')
Write-Host "Backing up full flash to $backup"
& $flashPython -m esptool --chip esp32 --port $Port --baud 115200 read-flash 0 ALL $backup
if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $backup)) {
    throw 'Backup failed. Upload cancelled; do not erase the board.'
}
& $buildPython -m platformio run -d $PSScriptRoot -e esp32devkit_v1 -t upload --upload-port $Port
if ($LASTEXITCODE -ne 0) { throw "Upload failed. Original flash backup: $backup" }
Write-Host "Upload complete. Original flash backup: $backup"
Write-Host 'Reconnect ESP32 to Pi, then start a fresh Pi run. Verify HELLO/HOLD/QUIET before driving.'
