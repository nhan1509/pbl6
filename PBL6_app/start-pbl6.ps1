param([switch]$PrepareOnly, [switch]$Lan)

$ErrorActionPreference = 'Stop'
$projectRoot = $PSScriptRoot
$backendRoot = Join-Path $projectRoot 'backend'
$pythonPath = Join-Path $backendRoot '.venv\Scripts\python.exe'
$buildRoot = Join-Path $projectRoot 'build'
$env:PYTHONUTF8 = '1'
$env:CI = 'true'

function Assert-Success([string]$Step) {
    if ($LASTEXITCODE -ne 0) { throw "$Step failed with code $LASTEXITCODE." }
}

function Test-DockerReady {
    # Windows PowerShell 5.1 turns native stderr into ErrorRecords. A stopped
    # daemon is expected during this probe and must not abort the launcher.
    $savedErrorAction = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $PSNativeCommandUseErrorActionPreference = $false
    try {
        & docker info --format '{{.ServerVersion}}' 2>&1 | Out-Null
        return $LASTEXITCODE -eq 0
    } finally {
        $ErrorActionPreference = $savedErrorAction
    }
}

function Invoke-AdbProbe([string[]]$Arguments, [int]$TimeoutMilliseconds = 5000) {
    # Drain both pipes asynchronously and bound each probe, since even an ADB
    # device listed as online can stop answering shell commands.
    $process = New-Object System.Diagnostics.Process
    $process.StartInfo.FileName = $adbPath
    # Probe arguments below are fixed ADB command words without spaces.
    $process.StartInfo.Arguments = $Arguments -join ' '
    $process.StartInfo.UseShellExecute = $false
    $process.StartInfo.CreateNoWindow = $true
    $process.StartInfo.RedirectStandardOutput = $true
    $process.StartInfo.RedirectStandardError = $true
    try {
        [void]$process.Start()
        $stdout = $process.StandardOutput.ReadToEndAsync()
        $stderr = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($TimeoutMilliseconds)) {
            $process.Kill()
            return
        }
        if ($process.ExitCode -eq 0 -and $stdout.Wait(1000)) {
            $stdout.Result -split '\r?\n'
        }
    } finally {
        $process.Dispose()
    }
}

function Wait-Backend {
    for ($attempt = 0; $attempt -lt 60; $attempt++) {
        try {
            $health = Invoke-RestMethod 'http://127.0.0.1:8000/health' -TimeoutSec 2
            $schema = Invoke-RestMethod 'http://127.0.0.1:8000/openapi.json' -TimeoutSec 2
            if ($health.status -eq 'ok' -and $schema.info.title -eq 'PBL6 Backend') { return }
        } catch {}
        Start-Sleep -Seconds 2
    }
    throw 'Backend did not start. Read build/backend-error.log.'
}

function Get-ProjectEmulator {
    foreach ($line in @(Invoke-AdbProbe -Arguments @('devices'))) {
        if ($line -match '^(emulator-\d+)\s+device\s*$') {
            $serial = $Matches[1]
            $name = @(Invoke-AdbProbe -Arguments @('-s',$serial,'emu','avd','name'))
            if (@($name | ForEach-Object { $_.Trim() }) -contains $avd) { return $line }
        }
    }
}

Push-Location $projectRoot
try {
    New-Item -ItemType Directory -Path $buildRoot -Force | Out-Null
    $flutterPath = (Get-Command flutter -ErrorAction Stop).Source
    $sdkPath = Join-Path $env:USERPROFILE 'AppData\Local\Android\Sdk'
    if ($env:ANDROID_HOME) { $sdkPath = $env:ANDROID_HOME }
    $adbPath = Join-Path $sdkPath 'platform-tools\adb.exe'
    $emulatorPath = Join-Path $sdkPath 'emulator\emulator.exe'
    if (-not (Test-Path -LiteralPath $adbPath)) { throw "Android SDK not found at $sdkPath." }
    $env:ANDROID_HOME = $sdkPath
    $pubCache = Join-Path $env:USERPROFILE 'AppData\Local\Pub\Cache'
    if (Test-Path -LiteralPath $pubCache) { $env:PUB_CACHE = $pubCache }
    $javaPath = 'C:\Program Files\Android\Android Studio\jbr'
    if (Test-Path -LiteralPath $javaPath) { $env:JAVA_HOME = $javaPath }

    Write-Host 'Starting Docker and PostgreSQL...'
    if (-not (Test-DockerReady)) {
        $dockerDesktop = Join-Path $env:USERPROFILE 'AppData\Local\Programs\DockerDesktop\Docker Desktop.exe'
        if (-not (Test-Path -LiteralPath $dockerDesktop)) { $dockerDesktop = 'C:\Program Files\Docker\Docker\Docker Desktop.exe' }
        if (-not (Test-Path -LiteralPath $dockerDesktop)) { throw 'Install Docker Desktop first.' }
        Start-Process -FilePath $dockerDesktop -WindowStyle Hidden
        for ($attempt = 0; $attempt -lt 60; $attempt++) {
            if (Test-DockerReady) { break }
            Start-Sleep -Seconds 3
        }
        if (-not (Test-DockerReady)) {
            throw 'Docker Desktop did not become ready. Open Docker Desktop and check its engine status, then run start-pbl6.cmd again.'
        }
    }

    if (-not (Test-Path -LiteralPath $pythonPath)) {
        & uv venv --python 3.12 (Join-Path $backendRoot '.venv')
        Assert-Success 'Python setup'
    }
    $lockPath = Join-Path $backendRoot 'requirements.lock'
    $lockHash = (Get-FileHash -LiteralPath $lockPath -Algorithm SHA256).Hash
    $stamp = Join-Path $backendRoot '.venv\installed-lock.txt'
    if (-not (Test-Path -LiteralPath $stamp) -or (Get-Content -LiteralPath $stamp -Raw).Trim() -ne $lockHash) {
        & uv pip install --python $pythonPath -r $lockPath
        Assert-Success 'Backend dependencies'
        Set-Content -LiteralPath $stamp -Value $lockHash
    }
    Push-Location $backendRoot
    try {
        & $pythonPath init_local.py
        Assert-Success 'Local configuration'
        & docker compose up -d --wait postgres
        Assert-Success 'PostgreSQL startup'
        & $pythonPath -m alembic upgrade head
        Assert-Success 'Database migration'
        & $pythonPath -m app.local_setup
        Assert-Success 'Local account and vehicle setup'
    } finally { Pop-Location }

    $listener = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    foreach ($processId in @($listener.OwningProcess | Select-Object -Unique)) {
        if ($processId) {
            $processInfo = Get-CimInstance Win32_Process -Filter "ProcessId=$processId"
            $parentInfo = Get-CimInstance Win32_Process -Filter "ProcessId=$($processInfo.ParentProcessId)"
            $owned = $processInfo.CommandLine -like "*$backendRoot*" -or $parentInfo.CommandLine -like "*$backendRoot*"
            if ($owned -and $processInfo.CommandLine -like '*uvicorn*app.main:app*') {
                Stop-Process -Id $processId
            } else { throw 'Port 8000 is used by another service. Stop that service first.' }
        }
    }
    $apiHost = if ($Lan) { '0.0.0.0' } else { '127.0.0.1' }
    $startApi = @{
        FilePath = $pythonPath
        ArgumentList = @('-m','uvicorn','app.main:app','--host',$apiHost,'--port','8000')
        WorkingDirectory = $backendRoot
        WindowStyle = 'Hidden'
        RedirectStandardOutput = (Join-Path $buildRoot 'backend.log')
        RedirectStandardError = (Join-Path $buildRoot 'backend-error.log')
    }
    Start-Process @startApi
    Wait-Backend
    Write-Host 'Backend is ready at http://127.0.0.1:8000/docs'
    Write-Host 'Login email and password are ADMIN_EMAIL and ADMIN_PASSWORD in backend/.env.'
    if ($PrepareOnly) { return }

    Write-Host 'Starting Android emulator...'
    $available = @(& $emulatorPath -list-avds)
    $avd = $available | Where-Object { $_ -eq 'PBL6_API35' } | Select-Object -First 1
    if (-not $avd) { $avd = $available | Where-Object { $_ -eq 'Small_Phone' } | Select-Object -First 1 }
    if (-not $avd) { $avd = $available | Where-Object { $_.Trim() } | Select-Object -First 1 }
    if (-not $avd) { throw 'Create one Android virtual device in Android Studio Device Manager first.' }
    Write-Host "Selected Android virtual device: $avd"
    $device = Get-ProjectEmulator
    if (-not $device) {
        $runningAvd = Get-CimInstance Win32_Process -Filter "Name='qemu-system-x86_64.exe'" | Where-Object {
            $_.CommandLine -match ('-avd\s+"?' + [regex]::Escape($avd) + '("?(\s|$))')
        }
        if (-not $runningAvd) {
            $startEmulator = @{
                FilePath = $emulatorPath
                ArgumentList = @('-avd',$avd,'-no-snapshot','-gpu','auto','-no-metrics','-crash-report-mode','never')
                WindowStyle = 'Normal'
                RedirectStandardOutput = (Join-Path $buildRoot 'emulator.log')
                RedirectStandardError = (Join-Path $buildRoot 'emulator-error.log')
            }
            Start-Process @startEmulator
        }
        Write-Host 'Waiting for the emulator to connect. Cold boot can take a few minutes...'
        $connectClock = [Diagnostics.Stopwatch]::StartNew()
        for ($attempt = 0; $attempt -lt 90 -and $connectClock.Elapsed.TotalSeconds -lt 180; $attempt++) {
            $device = Get-ProjectEmulator
            if ($device) { break }
            if ($attempt -gt 0 -and $attempt % 15 -eq 0) {
                Write-Host "Still waiting for emulator connection ($([int]$connectClock.Elapsed.TotalSeconds) seconds)..."
            }
            Start-Sleep -Seconds 2
        }
    }
    if (-not $device) { throw 'Emulator did not connect. Read build/emulator-error.log.' }
    $deviceId = ($device -split '\s+')[0]
    Write-Host "Emulator connected: $deviceId. Waiting for Android to finish booting..."
    $bootClock = [Diagnostics.Stopwatch]::StartNew()
    for ($attempt = 0; $attempt -lt 90 -and $bootClock.Elapsed.TotalSeconds -lt 180; $attempt++) {
        $boot = Invoke-AdbProbe -Arguments @('-s',$deviceId,'shell','getprop','sys.boot_completed')
        if ("$boot".Trim() -eq '1') { break }
        if ($attempt -gt 0 -and $attempt % 15 -eq 0) {
            Write-Host "Android is still booting ($([int]$bootClock.Elapsed.TotalSeconds) seconds)..."
        }
        Start-Sleep -Seconds 2
    }
    if ("$boot".Trim() -ne '1') { throw 'Android did not finish booting. Try Cold Boot in Device Manager.' }

    & $flutterPath --suppress-analytics pub get --offline
    Assert-Success 'Flutter dependencies'
    Write-Host 'Running app. Keep this terminal open. Press q in Flutter to stop the app.'
    & $flutterPath --suppress-analytics run -d $deviceId --dart-define=API_BASE_URL=http://10.0.2.2:8000
    Assert-Success 'Flutter run'
} finally { Pop-Location }
