param(
    [ValidateSet('serve', 'web-tests', 'pipeline-tests', 'model-tests', 'gnn-check')]
    [string]$Action = 'serve'
)
$ErrorActionPreference = 'Stop'
$capsisRepo = Split-Path $PSScriptRoot -Parent
$capsisConfig = Join-Path $capsisRepo '.local\settings.json'
$capsisEnvPath = "$env:USERPROFILE\capsis-env"
if (Test-Path -LiteralPath $capsisConfig) {
    $capsisSettings = Get-Content -LiteralPath $capsisConfig -Raw | ConvertFrom-Json
    $capsisEnvPath = $capsisSettings.EnvPath
    if ($capsisSettings.CleanDir) { $env:CAPSIS_CLEAN_DIR = $capsisSettings.CleanDir }
}
$capsisPython = Join-Path $capsisEnvPath 'Scripts\python.exe'
if (-not (Test-Path -LiteralPath $capsisPython)) { throw 'Run setup_test_env.ps1 first' }
switch ($Action) {
    'serve' { $capsisPart = 'web'; $capsisArgs = @('manage.py', 'runserver', '127.0.0.1:8000') }
    'web-tests' { $capsisPart = 'web'; $capsisArgs = @('-m', 'pytest', '-q', 'tests') }
    'pipeline-tests' { $capsisPart = 'pipeline'; $capsisArgs = @('-m', 'pytest', '-q', 'tests') }
    'model-tests' { $capsisPart = 'model'; $capsisArgs = @('-m', 'pytest', '-q', 'tests') }
    'gnn-check' { $capsisPart = 'model'; $capsisArgs = @('scripts/check_env.py') }
}
Push-Location (Join-Path $capsisRepo $capsisPart)
try { & $capsisPython @capsisArgs; $capsisExit = $LASTEXITCODE }
finally { Pop-Location }
exit $capsisExit
