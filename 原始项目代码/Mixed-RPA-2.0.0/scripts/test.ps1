$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (!(Test-Path $Python)) { throw "Run scripts/bootstrap.ps1 first." }
Push-Location .\workflow-service
try { $env:PYTHONPATH = "."; & $Python -m pytest .\tests } finally { Pop-Location }
Push-Location .\vision-service
try { $env:PYTHONPATH = "."; & $Python -m pytest .\tests } finally { Pop-Location }
npm test
