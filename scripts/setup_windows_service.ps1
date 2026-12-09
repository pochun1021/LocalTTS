param([string] $OverlayDir = 'models/service-api-overlay')
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$python = Join-Path $root 'models/breezyvoice-mvp/.venv/Scripts/python.exe'
if (-not (Test-Path $python)) { throw 'Run setup_windows_mvp.ps1 first.' }
$overlay = [System.IO.Path]::GetFullPath((Join-Path $root $OverlayDir))
if (-not (Test-Path $overlay)) {
    & $python -m pip install --target $overlay -r (Join-Path $root 'requirements-service.txt')
    if ($LASTEXITCODE -ne 0) { throw 'Service API overlay installation failed.' }
}
$env:PYTHONPATH = $overlay
& $python -c 'import fastapi, uvicorn; assert fastapi.__version__ == "0.109.0"; assert uvicorn.__version__ == "0.27.0.post1"'
if ($LASTEXITCODE -ne 0) { throw 'Service API overlay does not match the pinned dependencies.' }
& $python -c 'import torch, torchaudio; assert torch.version.cuda and torch.__version__.split("+")[0] == torchaudio.__version__.split("+")[0]'
if ($LASTEXITCODE -ne 0) { throw 'Existing CUDA model environment is inconsistent.' }
Write-Host "Service API overlay ready: $overlay"
