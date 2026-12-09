param(
    [Parameter(Mandatory = $true)] [string] $DataDir,
    [Parameter(Mandatory = $true)] [string] $KeysFile,
    [Parameter(Mandatory = $true)] [string] $LimitsJson,
    [string] $BindHost = '127.0.0.1',
    [int] $Port = 8766,
    [ValidateSet('auto', 'cuda:0', 'cpu')] [string] $Device = 'auto',
    [switch] $EnableRemote,
    [string] $TLSCert,
    [string] $TLSKey,
    [string] $OutputDir = ("outputs/windows-service-{0}" -f (Get-Date -Format 'yyyyMMdd-HHmmss'))
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $root
$python = Join-Path $root 'models/breezyvoice-mvp/.venv/Scripts/python.exe'
$overlay = Join-Path $root 'models/service-api-overlay'
if (-not (Test-Path $python) -or -not (Test-Path $overlay)) { throw 'Run deploy_windows_mvp.ps1 first.' }
if (-not (Test-Path $KeysFile) -or -not (Test-Path $LimitsJson)) { throw 'API key file and limits JSON must exist.' }
if ($EnableRemote -and (-not $TLSCert -or -not $TLSKey)) { throw 'Remote mode requires TLSCert and TLSKey.' }
if (-not $EnableRemote -and $BindHost -ne '127.0.0.1') { throw 'Non-loopback binding requires EnableRemote.' }
$output = [System.IO.Path]::GetFullPath((Join-Path $root $OutputDir))
if (Test-Path $output) { throw "Output directory already exists: $output" }
New-Item -ItemType Directory -Path $output -Force | Out-Null
$env:PYTHONPATH = $overlay
$env:HF_HUB_OFFLINE = '1'
$env:TRANSFORMERS_OFFLINE = '1'
$env:HF_HOME = Join-Path $root 'models/breezyvoice-p0b2/hf-cache'
$env:PYTHONUTF8 = '1'
$env:PYTHONUNBUFFERED = '1'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:MPLCONFIGDIR = Join-Path $output 'mpl-cache'
$env:XDG_CACHE_HOME = Join-Path $output 'app-cache'
$arguments = @('-m', 'localtts.service_api', '--host', $BindHost, '--port', "$Port",
               '--data-dir', ([System.IO.Path]::GetFullPath((Join-Path $root $DataDir))),
               '--keys-file', (Resolve-Path $KeysFile).Path,
               '--limits-json', (Resolve-Path $LimitsJson).Path,
               '--device', $Device, '--experimental-candidate')
if ($EnableRemote) {
    $arguments += @('--enable-remote', '--certfile', (Resolve-Path $TLSCert).Path,
                    '--keyfile', (Resolve-Path $TLSKey).Path)
}
Start-Transcript -Path (Join-Path $output 'service-console.txt') | Out-Null
try {
    & $python @arguments
    if ($LASTEXITCODE -ne 0) { throw "Service API exited with code $LASTEXITCODE" }
} finally {
    Stop-Transcript | Out-Null
}
