param(
    [Parameter(Mandatory = $true)] [string] $TorchVersion,
    [string] $TorchIndexUrl = 'https://download.pytorch.org/whl/cu128'
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$envDir = Join-Path $root 'models/breezyvoice-mvp/.venv'
if (Test-Path $envDir) { throw "Environment already exists: $envDir" }
& py -3.10 -m venv $envDir
if ($LASTEXITCODE -ne 0) { throw 'Python 3.10 venv creation failed' }
$python = Join-Path $envDir 'Scripts/python.exe'
& $python -m pip install --index-url $TorchIndexUrl "torch==$TorchVersion" "torchaudio==$TorchVersion"
if ($LASTEXITCODE -ne 0) { throw 'CUDA PyTorch installation failed' }
& $python -m pip install -r (Join-Path $root 'benchmarks/breezyvoice/requirements-windows.in')
if ($LASTEXITCODE -ne 0) { throw 'BreezyVoice dependencies failed' }
& $python -m pip install 'huggingface-hub<1'
if ($LASTEXITCODE -ne 0) { throw 'Model preparation dependency failed' }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependency consistency failed' }
& $python -m pip freeze | Set-Content -Path (Join-Path (Split-Path $envDir -Parent) 'pip-freeze.txt') -Encoding utf8
Write-Host "MVP environment ready: $python"
