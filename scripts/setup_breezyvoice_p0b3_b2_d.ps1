param(
    [Parameter(Mandatory = $true)] [string] $TorchVersion,
    [string] $TorchIndexUrl = 'https://download.pytorch.org/whl/cu128'
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$envDir = Join-Path $root 'models/breezyvoice-p0b3-b2-d/.venv'
$sourceRequirements = Join-Path $root 'models/breezyvoice-p0b2/source/requirements.txt'
if (Test-Path $envDir) { throw "Environment already exists: $envDir" }
if (-not (Test-Path $sourceRequirements)) { throw "Missing upstream requirements: $sourceRequirements" }

& py -3.10 -m venv $envDir
if ($LASTEXITCODE -ne 0) { throw 'Python 3.10 venv creation failed' }
$python = Join-Path $envDir 'Scripts/python.exe'
$filtered = Join-Path (Split-Path $envDir -Parent) 'requirements-windows-filtered.txt'
$constraints = Join-Path (Split-Path $envDir -Parent) 'constraints.txt'

# Keep upstream non-platform pins. Exclude its CUDA 11.8 index, PyTorch 2.3.1
# pins, and Linux-only ttsfrd wheels; the selected CUDA wheel is installed first.
$lines = Get-Content $sourceRequirements | Where-Object {
    $_ -notmatch '^--extra-index-url' -and
    $_ -notmatch '^(torch|torchaudio)==' -and
    $_ -notmatch '^https://www\.modelscope\.cn/.+\.whl$'
}
Set-Content -Path $filtered -Value $lines -Encoding utf8
Set-Content -Path $constraints -Value @("torch==$TorchVersion", "torchaudio==$TorchVersion", 'numpy<2') -Encoding utf8

& $python -m pip install --index-url $TorchIndexUrl "torch==$TorchVersion" "torchaudio==$TorchVersion"
if ($LASTEXITCODE -ne 0) { throw 'Selected CUDA PyTorch installation failed' }
& $python -m pip install -c $constraints -r $filtered 'onnxruntime==1.16.3'
if ($LASTEXITCODE -ne 0) { throw 'BreezyVoice dependency installation failed; keep the pip output for review' }
& $python -m pip check
if ($LASTEXITCODE -ne 0) { throw 'Dependency consistency check failed' }
& $python -m pip freeze | Set-Content -Path (Join-Path (Split-Path $envDir -Parent) 'pip-freeze.txt') -Encoding utf8
Write-Host "Environment ready: $python"
