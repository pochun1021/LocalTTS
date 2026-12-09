param([string] $OutputDir = 'outputs/windows-mvp')
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$python = Join-Path $root 'models/breezyvoice-mvp/.venv/Scripts/python.exe'
if (-not (Test-Path $python)) { throw 'Run setup_windows_mvp.ps1 first' }
$overlay = Join-Path $root 'models/service-api-overlay'
if (-not (Test-Path $overlay)) { throw 'Run setup_windows_service.ps1 first' }
if (Test-Path $OutputDir) { throw "Output directory already exists: $OutputDir" }
$outputParent = Split-Path $OutputDir -Parent
if ($outputParent -and -not (Test-Path $outputParent)) {
    New-Item -ItemType Directory -Path $outputParent -Force | Out-Null
}
New-Item -ItemType Directory -Path $OutputDir | Out-Null
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:PYTHONUTF8 = '1'
$env:PYTHONUNBUFFERED = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:HF_HOME = Join-Path $root 'models/breezyvoice-p0b2/hf-cache'
$env:PYTHONPATH = $overlay
$env:MPLCONFIGDIR = Join-Path $OutputDir 'mpl-cache'
$env:XDG_CACHE_HOME = Join-Path $OutputDir 'app-cache'
$log = Join-Path $OutputDir 'console.txt'
Start-Transcript -Path $log
try {
    $cudaReport = Join-Path $OutputDir 'cuda-smoke.json'
    & $python scripts/localtts.py smoke --device cuda:0 --output $cudaReport
    $nativeStage = if ($LASTEXITCODE -eq 0) { 'smoke passed' } else { 'smoke failed' }
    if ($LASTEXITCODE -eq 0) {
        & $python scripts/localtts.py benchmark --device cuda:0 --output (Join-Path $OutputDir 'cuda-benchmark.json')
        $nativeStage = if ($LASTEXITCODE -eq 0) { 'benchmark passed' } else { 'benchmark failed' }
    }
    if ($LASTEXITCODE -eq 0 -and $nativeStage -eq 'benchmark passed') {
        & $python scripts/localtts.py srt --device cuda:0 --output (Join-Path $OutputDir 'cuda-srt.json')
        $nativeStage = if ($LASTEXITCODE -eq 0) { 'SRT passed' } else { 'SRT failed' }
    }
    Set-Content -Path (Join-Path $OutputDir 'native-cuda-status.txt') -Value $nativeStage
    foreach ($mode in @('smoke', 'benchmark', 'srt')) {
        $report = Join-Path $OutputDir "auto-$mode.json"
        & $python scripts/localtts.py $mode --device auto --output $report
        if ($LASTEXITCODE -ne 0) { throw "auto $mode FAILED; inspect $report" }
    }
    foreach ($mode in @('smoke', 'benchmark', 'srt')) {
        $report = Join-Path $OutputDir "cpu-$mode.json"
        & $python scripts/localtts.py $mode --device cpu --output $report
        if ($LASTEXITCODE -ne 0) { throw "CPU $mode FAILED; inspect $report" }
    }
    & $python scripts/verify_service_api_real_http.py --device auto --output (Join-Path $OutputDir 'service-api-auto.json')
    if ($LASTEXITCODE -ne 0) { throw 'Real Service API auto validation failed.' }
    & $python scripts/verify_service_api_real_http.py --device cpu --output (Join-Path $OutputDir 'service-api-cpu.json')
    if ($LASTEXITCODE -ne 0) { throw 'Real Service API CPU validation failed.' }
    & git rev-parse HEAD | Set-Content -Path (Join-Path $OutputDir 'git-head.txt')
} finally { Stop-Transcript }
Write-Host "CUDA, auto, CPU, Service API evidence ready; inspect actual_device and device_events: $OutputDir"
