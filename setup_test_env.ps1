param(
    [string]$EnvPath = "$env:USERPROFILE\capsis-env",
    [string]$Python = 'python',
    [string]$CleanDir = $env:CAPSIS_CLEAN_DIR,
    [switch]$Gnn,
    [ValidateSet('cpu', 'cu124')][string]$TorchBuild = 'cpu'
)
$ErrorActionPreference = 'Stop'
$capsisRepo = $PSScriptRoot
$capsisPython = Join-Path $EnvPath 'Scripts\python.exe'

function Invoke-CapsisPython {
    & $capsisPython @args
    if ($LASTEXITCODE -ne 0) { throw "Python command failed (exit $LASTEXITCODE)" }
}

if (-not (Test-Path -LiteralPath $capsisPython)) {
    & $Python -c "import sys; assert (3, 10) <= sys.version_info[:2] <= (3, 12), 'Use Python 3.11 or 3.12 with -Python <path>'"
    if ($LASTEXITCODE -ne 0) { throw 'A compatible Python is required' }
    & $Python -m venv $EnvPath
    if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed' }
}
Invoke-CapsisPython -c "import sys; assert (3, 10) <= sys.version_info[:2] <= (3, 12), 'Use a Python 3.11 or 3.12 environment'"

if ($Gnn) {
    Invoke-CapsisPython -m pip install "torch==2.6.0+$TorchBuild" --index-url "https://download.pytorch.org/whl/$TorchBuild"
    Invoke-CapsisPython -m pip install -r "$capsisRepo\requirements-dev.txt" -r "$capsisRepo\model\requirements-gnn.txt"
} else {
    Invoke-CapsisPython -m pip install -r "$capsisRepo\requirements-dev.txt"
}
Invoke-CapsisPython -m pip check

# Resolve both packages from this checkout, rather than a separate OneDrive code copy.
$capsisSites = & $capsisPython -c "import sysconfig; print(sysconfig.get_path('purelib'))"
if ($LASTEXITCODE -ne 0) { throw 'Cannot locate site-packages' }
[System.IO.File]::WriteAllLines(
    (Join-Path $capsisSites 'capsis-local.pth'),
    @("$capsisRepo\pipeline", "$capsisRepo\model"),
    [System.Text.UTF8Encoding]::new($false)
)

$capsisLocal = Join-Path $capsisRepo '.local'
New-Item -ItemType Directory -Path $capsisLocal -Force | Out-Null
@{ EnvPath = $EnvPath; CleanDir = $CleanDir } | ConvertTo-Json |
    Set-Content -LiteralPath (Join-Path $capsisLocal 'settings.json') -Encoding utf8
if ($CleanDir) { $env:CAPSIS_CLEAN_DIR = $CleanDir }

foreach ($capsisPart in @('pipeline', 'model', 'web')) {
    Push-Location (Join-Path $capsisRepo $capsisPart)
    try { Invoke-CapsisPython -m pytest -q tests }
    finally { Pop-Location }
}
if ($Gnn) { Invoke-CapsisPython "$capsisRepo\model\scripts\check_env.py" }
Write-Host "Ready. Start the web app: .\scripts\dev.ps1 serve"
