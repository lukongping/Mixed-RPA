param(
    [ValidateSet("Lite", "Full")][string]$Edition = "Lite",
    [switch]$SkipInstall
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (!(Test-Path $Python)) { throw "Run scripts/bootstrap.ps1 first." }
if (!$SkipInstall) { & $Python -m pip install -r .\scripts\packaging-requirements.txt }

npm --workspace browser-service run build
& $Python -m PyInstaller --noconfirm --clean .\workflow-service\workflow.spec
$env:MIXED_RPA_EDITION = $Edition
& $Python -m PyInstaller --noconfirm --clean .\vision-service\vision.spec

$Services = Join-Path $Root "frontend\resources\services"
Remove-Item $Services -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force (Join-Path $Services "browser") | Out-Null
Copy-Item .\dist\MixedRpaWorkflow.exe $Services
Copy-Item .\dist\MixedRpaVision.exe $Services
Copy-Item .\browser-service\dist\* (Join-Path $Services "browser") -Recurse

$Runtime = Join-Path $Root ".runtime-build\browser"
Remove-Item $Runtime -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $Runtime | Out-Null
Copy-Item .\browser-service\package.json $Runtime
$env:PLAYWRIGHT_BROWSERS_PATH = "0"
npm install --prefix $Runtime --omit=dev
Copy-Item (Join-Path $Runtime "node_modules") $Services -Recurse

if ($Edition -eq "Full") {
    $Models = Join-Path $Root "vision-service\models"
    if (Test-Path $Models) { Copy-Item $Models (Join-Path $Services "models") -Recurse -Force }
}

$env:MIXED_RPA_BUILD_EDITION = $Edition
npm --workspace frontend run build
$Output = Join-Path $Root "dist\portable\$Edition"
New-Item -ItemType Directory -Force $Output | Out-Null
Copy-Item .\frontend\release\* $Output -Recurse -Force
Write-Host "Mixed-RPA $Edition portable artifacts created in $Output"
