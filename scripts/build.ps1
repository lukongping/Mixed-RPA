param(
    [ValidateSet("Lite", "Full")][string]$Edition = "Full",
    [switch]$SkipInstall
)
$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "package-portable.ps1") -Edition $Edition -SkipInstall:$SkipInstall
