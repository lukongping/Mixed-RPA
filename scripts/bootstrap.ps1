param(
    [switch]$Lite,
    [switch]$SkipPlaywright
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

if (!(Test-Path .venv)) {
    $PyVersion = $null
    foreach ($ver in @("3.12", "3.11")) {
        $result = & py -$ver --version 2>&1
        if ($LASTEXITCODE -eq 0) {
            $PyVersion = $ver
            Write-Host "Found Python $PyVersion via py launcher"
            break
        }
    }
    if ($PyVersion) {
        & py -$PyVersion -m venv .venv
    } else {
        $result = & python --version 2>&1
        if ($LASTEXITCODE -eq 0) {
            Write-Host "Using python from PATH: $result"
            & python -m venv .venv
        } else {
            throw "No suitable Python (3.11+) found. Please install Python 3.11 or 3.12."
        }
    }
}

& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\pip.exe install -r .\workflow-service\requirements.txt

if ($Lite) {
    & .\.venv\Scripts\pip.exe install -r .\vision-service\requirements-lite.txt
} else {
    & .\.venv\Scripts\pip.exe install -r .\vision-service\requirements-full.txt
}

$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $Root ".playwright"
$env:PLAYWRIGHT_EXECUTABLE_PATH = "G:\App\Chrome\Application\chrome.exe"
$env:PLAYWRIGHT_BROWSER_CHANNEL = "chrome"
$env:MIXED_RPA_HOME = Join-Path $Root ".mixed-rpa"
$env:PIP_CACHE_DIR = Join-Path $Root ".cache\pip"
$env:ELECTRON_SKIP_BINARY_DOWNLOAD = "1"
$env:ELECTRON_MIRROR = "https://npmmirror.com/mirrors/electron/"

npm install

if ($SkipPlaywright) {
    Write-Host "Skipping Playwright browser installation (-SkipPlaywright specified)."
    Write-Host "Install later with: npx playwright install chromium"
} else {
    $PlaywrightDir = Join-Path $Root ".playwright"
    if (Test-Path $PlaywrightDir) {
        Write-Host "Playwright browsers already installed at $PlaywrightDir, skipping."
    } else {
        Write-Host "Installing Playwright Chromium browser (to $PlaywrightDir)..."
        npx playwright install chromium
    }
}

Write-Host ""
Write-Host "Mixed-RPA dependencies installed."
Write-Host "  Playwright browsers: $env:PLAYWRIGHT_BROWSERS_PATH"
Write-Host "  Mixed-RPA data:      $env:MIXED_RPA_HOME"
