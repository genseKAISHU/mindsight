param([string]$Python = "python")
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
Push-Location (Join-Path $root 'backend')
try {
    $tempDir = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
    & $Python -m pytest -q --basetemp $tempDir
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally { Pop-Location }

Push-Location (Join-Path $root 'frontend')
try {
    npm.cmd test
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    npm.cmd run build
    exit $LASTEXITCODE
} finally { Pop-Location }
