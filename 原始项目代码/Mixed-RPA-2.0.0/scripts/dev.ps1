$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (!(Test-Path $Python)) { throw "Run scripts/bootstrap.ps1 first." }

$Jobs = @()
$Jobs += Start-Process -PassThru -NoNewWindow $Python -ArgumentList "vision-service/run.py"
$Jobs += Start-Process -PassThru -NoNewWindow $Python -ArgumentList "workflow-service/run.py"
$Jobs += Start-Process -PassThru -NoNewWindow npm -ArgumentList "--workspace browser-service run dev"
try {
    npm --workspace frontend run dev
} finally {
    $Jobs | ForEach-Object { if (!$_.HasExited) { Stop-Process -Id $_.Id -Force } }
}
