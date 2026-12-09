param(
    [string] $TorchVersion = '2.7.1',
    [string] $TorchIndexUrl = 'https://download.pytorch.org/whl/cu128',
    [string] $OutputDir = ("outputs/windows-mvp-{0}" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root

$output = [System.IO.Path]::GetFullPath((Join-Path $root $OutputDir))
if (Test-Path $output) { throw "Output directory already exists: $output" }
New-Item -ItemType Directory -Path $output -Force | Out-Null
$env:HF_HOME = Join-Path $root 'models/breezyvoice-p0b2/hf-cache'
$env:PIP_CACHE_DIR = Join-Path $root 'models/breezyvoice-mvp/pip-cache'
$env:PYTHONUTF8 = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
Start-Transcript -Path (Join-Path $output 'deploy-console.txt') | Out-Null
try {
    if (-not (Get-Command git -ErrorAction SilentlyContinue)) { throw 'Git is required to prepare the pinned model source.' }
    if (-not (Get-Command py -ErrorAction SilentlyContinue)) { throw 'Python 3.10 launcher (py) is required.' }
    & py -3.10 -c 'import sys; assert sys.version_info[:2] == (3, 10), sys.version'
    if ($LASTEXITCODE -ne 0) { throw 'Python 3.10 is required.' }
    if (-not (Get-Command nvidia-smi -ErrorAction SilentlyContinue)) { throw 'NVIDIA driver / nvidia-smi is required.' }
    & nvidia-smi
    if ($LASTEXITCODE -ne 0) { throw 'NVIDIA driver check failed.' }
    Write-Host "Selected CUDA PyTorch: $TorchVersion from $TorchIndexUrl"
    $python = Join-Path $root 'models/breezyvoice-mvp/.venv/Scripts/python.exe'
    if (-not (Test-Path $python)) {
        & (Join-Path $PSScriptRoot 'setup_windows_mvp.ps1') -TorchVersion $TorchVersion -TorchIndexUrl $TorchIndexUrl
        if (-not (Test-Path $python)) { throw 'Virtual environment setup failed.' }
    } else {
        & $python -m pip check
        if ($LASTEXITCODE -ne 0) { throw 'Existing virtual environment has inconsistent dependencies.' }
        & $python -c 'import sys, torch, torchaudio; assert sys.version_info[:2] == (3, 10); assert torch.__version__.split("+")[0] == sys.argv[1]; assert torchaudio.__version__.split("+")[0] == sys.argv[1]; assert torch.version.cuda' $TorchVersion
        if ($LASTEXITCODE -ne 0) { throw 'Existing virtual environment does not match the requested CUDA PyTorch version.' }
    }
    & $python (Join-Path $PSScriptRoot 'prepare_windows_model.py')
    if ($LASTEXITCODE -ne 0) { throw 'Pinned model preparation failed.' }
    & (Join-Path $PSScriptRoot 'setup_windows_service.ps1')
    if (-not $?) { throw 'Service API overlay preparation failed.' }
    & $python -m pip freeze | Set-Content -Path (Join-Path $output 'pip-freeze.txt') -Encoding utf8
    if ($LASTEXITCODE -ne 0) { throw 'Unable to record installed packages.' }
    & (Join-Path $PSScriptRoot 'run_windows_mvp.ps1') -OutputDir (Join-Path $output 'results')
    if (-not $?) { throw 'MVP tests failed; inspect results and console logs.' }
} finally {
    Stop-Transcript | Out-Null
}
Write-Host "Evidence ready: $output"
