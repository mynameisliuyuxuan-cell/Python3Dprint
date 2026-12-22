param([string]$Python = "python")
$ErrorActionPreference = "Stop"
$projectRoot = Split-Path -Parent $PSScriptRoot
$buildPython = Join-Path $projectRoot ".venv-build\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $buildPython)) {
    & $Python -m venv (Join-Path $projectRoot ".venv-build")
    if ($LASTEXITCODE) { throw "Cannot create build environment" }
}
& $buildPython -c "import sys,struct; assert sys.version_info[:2]==(3,14) and struct.calcsize('P')==8, 'Use CPython 3.14 x64'"
if ($LASTEXITCODE) { throw "Unsupported build interpreter" }
& $buildPython -m pip install -r (Join-Path $projectRoot "requirements-build.txt")
if ($LASTEXITCODE) { throw "Build dependency installation failed" }
& $buildPython (Join-Path $PSScriptRoot "collect_licenses.py")
if ($LASTEXITCODE) { throw "License collection failed" }
& $buildPython -m PyInstaller --noconfirm --distpath (Join-Path $projectRoot "dist/porous") --workpath (Join-Path $projectRoot "build/porous") (Join-Path $PSScriptRoot "LayerLab.spec")
if ($LASTEXITCODE) { throw "PyInstaller failed" }
Write-Host "Candidate build: $projectRoot\dist\porous\LayerLab\LayerLab.exe"
