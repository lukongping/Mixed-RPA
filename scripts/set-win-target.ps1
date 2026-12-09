# Sets electron-builder win.target in frontend/package.json.
# Called by scripts/one-click-package.bat (menu 2/3) to temporarily enable nsis,
# and to restore the default targets afterwards.
# Uses explicit UTF-8 (no BOM) read/write so the Chinese description in
# package.json is never corrupted on PowerShell 5.1 (which defaults to ANSI).
param(
    [Parameter(Mandatory = $true)][string]$Target,  # comma separated, e.g. "nsis" / "portable,zip" / "nsis,portable,zip"
    [switch]$RemoveNsis
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Pkg = Join-Path $Root "frontend\package.json"
$Utf8NoBom = New-Object System.Text.UTF8Encoding($false)

$j = Get-Content $Pkg -Raw -Encoding UTF8 | ConvertFrom-Json

# Parse target list (single-element arrays must stay arrays for electron-builder)
$targets = @($Target -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ })
$j.build.win.target = New-Object System.Collections.ArrayList
foreach ($t in $targets) { [void]$j.build.win.target.Add($t) }

if ($RemoveNsis) {
    if ($j.build.PSObject.Properties['nsis']) {
        $j.build.PSObject.Properties.Remove('nsis')
    }
} else {
    if (-not $j.build.PSObject.Properties['nsis']) {
        $j.build | Add-Member -NotePropertyName nsis -NotePropertyValue ([pscustomobject]@{
            oneClick                            = $false
            allowToChangeInstallationDirectory  = $true
            createDesktopShortcut               = $true
            createStartMenuShortcut             = $true
            shortcutName                        = 'Mixed-RPA'
        })
    }
}

[System.IO.File]::WriteAllText($Pkg, ($j | ConvertTo-Json -Depth 10), $Utf8NoBom)
$nsisState = if ($null -ne $j.build.PSObject.Properties['nsis']) { "nsis=on" } else { "nsis=off" }
Write-Host "win.target=$($j.build.win.target -join ',') $nsisState"
