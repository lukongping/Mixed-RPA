<#
.SYNOPSIS
    Download PaddleOCR official Chinese (ch) recognition models: det + rec + cls.
.DESCRIPTION
    Models are downloaded from PaddleOCR official Baidu CDN.
    Default output: vision-service/models/ch/ with structure:
        models/ch/det/  <- text detection
        models/ch/rec/  <- text recognition
        models/ch/cls/  <- direction classifier
    Skips if files already exist and size > 1KB.
.PARAMETER ModelDir
    Output root directory (default: vision-service\models)
.PARAMETER Language
    Language, only "ch" supported (default)
.PARAMETER Force
    Force re-download even if files exist
#>
param(
    [string]$ModelDir = (Join-Path (Split-Path -Parent $PSScriptRoot) "vision-service\models"),
    [ValidateSet("ch")][string]$Language = "ch",
    [switch]$Force
)
$ErrorActionPreference = "Stop"

# ========== Official model download URLs (PaddleOCR 2.x release) ==========
$models = @{
    det = @(
        "https://paddleocr.bj.bcebos.com/PP-OCRv4/chinese/ch_PP-OCRv4_det_infer.tar",
        @("inference.pdmodel", "inference.pdiparams")
    )
    rec = @(
        "https://paddleocr.bj.bcebos.com/PP-OCRv4/chinese/ch_PP-OCRv4_rec_infer.tar",
        @("inference.pdmodel", "inference.pdiparams")
    )
    cls = @(
        "https://paddleocr.bj.bcebos.com/dygraph_v2.0/ch/ch_ppocr_mobile_v2.0_cls_infer.tar",
        @("inference.pdmodel", "inference.pdiparams")
    )
}

$root = Join-Path $ModelDir $Language
New-Item -ItemType Directory -Force $root | Out-Null
Write-Host "==> OCR model output dir: $root"

$ProgressPreference = "SilentlyContinue"
function Expand-Tar($tar, $dst) {
    if (!(Test-Path $dst)) { New-Item -ItemType Directory -Force $dst | Out-Null }
    tar -xf $tar -C $dst 2>&1 | Out-Null
}

foreach ($kind in $models.Keys) {
    $url, $requiredFiles = $models[$kind]
    $kindDir = Join-Path $root $kind
    $hasAll = $true
    foreach ($f in $requiredFiles) {
        $p = Join-Path $kindDir $f
        if (!(Test-Path $p) -or (Get-Item $p).Length -lt 1024) { $hasAll = $false; break }
    }
    if ($hasAll -and -not $Force) {
        Write-Host "  [$kind] model exists, skip"
        continue
    }
    New-Item -ItemType Directory -Force $kindDir | Out-Null
    $tar = Join-Path $env:TEMP "mixed-rpa_ocr_${kind}_$(Get-Date -Format 'yyyyMMddHHmmss').tar"
    try {
        Write-Host "  [$kind] downloading: $url"
        Invoke-WebRequest -Uri $url -OutFile $tar -UseBasicParsing -TimeoutSec 600
        if (!(Test-Path $tar) -or (Get-Item $tar).Length -lt 100KB) {
            Write-Warning "  [$kind] download size too small, aborting"
            throw "Download size too small"
        }
        $tmp = Join-Path $env:TEMP "mixed-rpa_ocr_${kind}_unpack_$(Get-Random)"
        Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
        New-Item -ItemType Directory -Force $tmp | Out-Null
        Expand-Tar $tar $tmp
        $inferDir = Get-ChildItem $tmp -Directory | Select-Object -First 1
        if ($inferDir) {
            foreach ($f in $requiredFiles) {
                $src = Get-ChildItem $inferDir.FullName -Filter $f -Recurse -ErrorAction SilentlyContinue | Select-Object -First 1
                if ($src) {
                    Copy-Item $src.FullName (Join-Path $kindDir $f) -Force
                    Write-Host "    + $f  ->  $kindDir"
                } else {
                    Write-Warning "    ! $f not found in tar"
                }
            }
        }
        Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
    } catch {
        Write-Warning "  [$kind] download failed: $($_.Exception.Message)"
        Write-Host "    ==> Manual: download from $url, extract and copy inference.pdmodel / inference.pdiparams to $kindDir\"
    } finally {
        Remove-Item $tar -Force -ErrorAction SilentlyContinue
    }
}

Write-Host ""
Write-Host "==> Final model check:"
$allOk = $true
foreach ($kind in $models.Keys) {
    $kindDir = Join-Path $root $kind
    $missing = @()
    foreach ($f in $models[$kind][1]) {
        if (!(Test-Path (Join-Path $kindDir $f))) { $missing += $f }
    }
    if ($missing.Count -eq 0) {
        Write-Host "  [$kind] OK"
    } else {
        Write-Host "  [$kind] MISSING: $($missing -join ', ')"
        $allOk = $false
    }
}
if (-not $allOk) { exit 1 }
