# Mixed-RPA - 启动 Chrome 调试模式
# 双击运行（或右键 -> 使用 PowerShell 运行）

$ErrorActionPreference = "Stop"
$DebugPort = 9222
$Root = Split-Path -Parent $PSScriptRoot
$UserDataDir = Join-Path $Root ".chrome-debug-profile"

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  Mixed-RPA - 启动 Chrome 调试模式" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# ---------- 1. 查找 Chrome.exe ----------
$ChromeCandidates = @(
    "G:\App\Chrome\Application\chrome.exe",
    "C:\Program Files\Google\Chrome\Application\chrome.exe",
    "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe",
    "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe"
)

$ChromePath = $null
foreach ($c in $ChromeCandidates) {
    if (Test-Path $c) { $ChromePath = $c; break }
}

if (-not $ChromePath) {
    Write-Host "[错误] 找不到 Chrome.exe！" -ForegroundColor Red
    Write-Host "请手动安装 Chrome 或修改脚本中的 `$ChromeCandidates 列表。"
    Read-Host "按回车键退出"
    exit 1
}

Write-Host "[信息] 找到 Chrome: " -NoNewline
Write-Host $ChromePath -ForegroundColor Green

# ---------- 2. 准备用户数据目录 ----------
if (-not (Test-Path $UserDataDir)) {
    New-Item -ItemType Directory -Path $UserDataDir -Force | Out-Null
}

Write-Host "[信息] 调试端口: " -NoNewline
Write-Host $DebugPort -ForegroundColor Yellow
Write-Host "[信息] 用户数据: " -NoNewline
Write-Host $UserDataDir -ForegroundColor Yellow
Write-Host ""

# ---------- 3. 检查端口是否已被占用 ----------
$PortInUse = Get-NetTCPConnection -LocalPort $DebugPort -ErrorAction SilentlyContinue
if ($PortInUse) {
    Write-Host "[警告] 端口 $DebugPort 已被占用（PID: $($PortInUse.OwningProcess)）" -ForegroundColor Yellow
    Write-Host "       可能已经有一个调试模式的 Chrome 在运行。"
    Write-Host "       如果需要重新启动，请先运行 停止Chrome调试模式.ps1"
    Write-Host ""

    # 尝试激活已有的 Chrome（打开新标签页）
    try {
        Start-Process $ChromePath -ArgumentList "--remote-debugging-port=$DebugPort", "--user-data-dir=`"$UserDataDir`""
    } catch {
        Write-Host "       已尝试在现有浏览器打开新窗口。"
    }
} else {
    # ---------- 4. 启动 Chrome ----------
    Write-Host "[启动] 正在启动 Chrome（调试模式）..." -ForegroundColor Green
    Write-Host "       启动后请在该浏览器中手动打开需要操作的页面（如抖音）。"
    Write-Host "       Mixed-RPA 将通过 CDP 连接到这个浏览器进行操作。"
    Write-Host ""

    $Args = @(
        "--remote-debugging-port=$DebugPort",
        "--user-data-dir=`"$UserDataDir`"",
        "--no-first-run",
        "--no-default-browser-check"
    )

    Start-Process $ChromePath -ArgumentList $Args
}

# ---------- 5. 等待端口就绪 ----------
Write-Host "[等待] 正在检测调试端口..." -NoNewline
$MaxWait = 30
for ($i = 0; $i -lt $MaxWait; $i++) {
    Start-Sleep -Milliseconds 500
    $Ready = Get-NetTCPConnection -LocalPort $DebugPort -State Listen -ErrorAction SilentlyContinue
    if ($Ready) {
        Write-Host " 就绪！" -ForegroundColor Green
        break
    }
    Write-Host "." -NoNewline
}

Write-Host ""
Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  完成！现在可以：" -ForegroundColor Green
Write-Host "  1. 在这个 Chrome 窗口中打开你要操作的页面（如抖音）"
Write-Host "  2. 在 Mixed-RPA 的「启动浏览器」节点中："
Write-Host "     - 勾选「连接已有浏览器」"
Write-Host "     - CDP 地址填: http://127.0.0.1:$DebugPort"
Write-Host "  3. 点击运行即可直接在这个浏览器上操作"
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""
Read-Host "按回车键关闭此窗口"
