param(
    [string] $OutputDir = ("outputs/windows-webui-{0}" -f (Get-Date -Format 'yyyyMMdd-HHmmss')),
    [int] $Port = 8765
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$python = Join-Path $root 'models/breezyvoice-mvp/.venv/Scripts/python.exe'
if (-not (Test-Path $python)) { throw 'Run deploy_windows_mvp.ps1 first.' }
$overlay = Join-Path $root 'models/service-api-overlay'
if (-not (Test-Path $overlay)) { throw 'Run setup_windows_service.ps1 first.' }
$env:PYTHONPATH = $overlay
$output = [System.IO.Path]::GetFullPath((Join-Path $root $OutputDir))
if (Test-Path $output) { throw "Output directory already exists: $output" }
New-Item -ItemType Directory -Path $output -Force | Out-Null
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:HF_HOME = Join-Path $root 'models/breezyvoice-p0b2/hf-cache'
$env:PYTHONUTF8 = '1'
$env:PYTHONUNBUFFERED = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:MPLCONFIGDIR = Join-Path $output 'mpl-cache'
$env:XDG_CACHE_HOME = Join-Path $output 'app-cache'
Start-Transcript -Path (Join-Path $output 'webui-console.txt') | Out-Null
try {
    & $python scripts/localtts.py serve --device auto --experimental-candidate --port $Port
    if ($LASTEXITCODE -ne 0) { throw "Web UI exited with code $LASTEXITCODE" }
} finally {
    Stop-Transcript | Out-Null
}
