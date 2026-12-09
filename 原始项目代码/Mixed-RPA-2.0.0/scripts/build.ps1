param(
    [ValidateSet("Lite", "Full")][string]$Edition = "Lite",
    [switch]$SkipInstall
)
$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "package-portable.ps1") -Edition $Edition -SkipInstall:$SkipInstall
