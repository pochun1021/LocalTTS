param([string] $OutputDir = 'outputs/windows-mvp')
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$python = Join-Path $root 'models/breezyvoice-mvp/.venv/Scripts/python.exe'
if (-not (Test-Path $python)) { throw 'Run setup_windows_mvp.ps1 first' }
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
$env:MPLCONFIGDIR = Join-Path $OutputDir 'mpl-cache'
$env:XDG_CACHE_HOME = Join-Path $OutputDir 'app-cache'
$log = Join-Path $OutputDir 'console.txt'
Start-Transcript -Path $log
try {
    $cudaReport = Join-Path $OutputDir 'cuda-smoke.json'
    & $python scripts/localtts.py smoke --device cuda:0 --output $cudaReport
    $modeDevice = if ($LASTEXITCODE -eq 0) { 'cuda:0' } else { 'auto' }
    $modes = if ($modeDevice -eq 'cuda:0') { @('benchmark', 'srt') } else { @('smoke', 'benchmark', 'srt') }
    if ($modeDevice -eq 'auto') {
        Write-Host 'Native CUDA smoke failed; preserving evidence and testing documented auto fallback.'
    }
    foreach ($mode in $modes) {
        $report = Join-Path $OutputDir "$mode.json"
        & $python scripts/localtts.py $mode --device $modeDevice --output $report
        if ($LASTEXITCODE -ne 0) { throw "$mode FAILED; later phases not run. See $report" }
    }
} finally { Stop-Transcript }
Write-Host "Smoke, 16-case benchmark and SRT completed with requested device $modeDevice. Check actual_device in each JSON: $OutputDir"
