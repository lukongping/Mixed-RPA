param([switch]$Lite)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (!(Test-Path .venv)) {
    py -3.11 -m venv .venv
}

& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\pip.exe install -r .\workflow-service\requirements.txt

if ($Lite) {
    & .\.venv\Scripts\pip.exe install -r .\vision-service\requirements-lite.txt
} else {
    & .\.venv\Scripts\pip.exe install -r .\vision-service\requirements-full.txt
}

npm install
$env:PLAYWRIGHT_BROWSERS_PATH = "0"
npx playwright install chromium
Write-Host "Mixed-RPA dependencies installed."
