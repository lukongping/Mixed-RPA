param(
    # 加 -Desktop 启动 Electron 桌面端（遮罩/日志复制/OCR-ORB 测试等完整功能）；
    # 不带参数则保持纯网页模式（仅浏览器自动化 UI，无桌面端遮罩与日志复制）
    [switch]$Desktop
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (!(Test-Path $Python)) { throw "Run scripts/bootstrap.ps1 first." }

# cmd.exe 绝对路径（在 Windows 上始终可用）
$CmdExe = Join-Path $env:SystemRoot "System32\cmd.exe"

# === 最小化端口占用清理（避免 $pid 命名冲突，用 netstat 解析） ===
foreach ($Port in 8765, 8766, 8767, 5173) {
    $lines = netstat -ano | findstr ":$Port" | findstr "LISTENING"
    if ($lines) {
        foreach ($ln in ($lines -split "`r?`n")) {
            if ([string]::IsNullOrWhiteSpace($ln)) { continue }
            $parts = $ln.Trim() -split "\s+"
            if ($parts.Count -ge 2) {
                $procId = $parts[$parts.Count - 1]
                try { taskkill /F /PID $procId /T *> $null | Out-Null } catch { }
            }
        }
    }
}
# 清理残留的本项目 Electron 进程（仅限本仓库 node_modules 内的 electron.exe，不影响其他软件）
Get-CimInstance Win32_Process -Filter "Name='electron.exe'" | Where-Object { $_.ExecutablePath -like "$Root*" } | ForEach-Object {
    try { taskkill /F /T /PID $_.ProcessId *> $null } catch { }
}
Start-Sleep -Milliseconds 300

$Jobs = @()
Write-Host "[dev] 启动 vision-service (http://127.0.0.1:8766) ..."
$Jobs += Start-Process -PassThru -NoNewWindow $Python -ArgumentList "vision-service/run.py"
Write-Host "[dev] 启动 workflow-service (http://127.0.0.1:8765) ..."
$Jobs += Start-Process -PassThru -NoNewWindow $Python -ArgumentList "workflow-service/run.py"
Write-Host "[dev] 启动 browser-service (http://127.0.0.1:8767) ..."
# 用 cmd.exe /c 启动 browser-service（后台），绕过 Start-Process 不能直接启动 .cmd 的问题
$Jobs += Start-Process -PassThru -NoNewWindow -FilePath $CmdExe -ArgumentList "/c", "npm --workspace browser-service run dev"
try {
    if ($Desktop) {
        # Electron 桌面端：vite + tsc watch + electron（等待 preload.cjs 就绪）
        $Preload = Join-Path $Root "frontend\dist-electron\preload.cjs"
        if (!(Test-Path $Preload)) {
            Write-Host "[dev] 首次运行，先构建 preload.cjs ..."
            & npm --workspace frontend run build-preload
        }
        Write-Host "[dev] 启动前端 + Electron 桌面端（完整功能），关闭 Electron 窗口即停止全部服务 ..."
        Write-Host "[dev] 提示：vision-service 首次启动需加载 OCR 模型（约 20 秒），期间日志可能短暂停顿，属正常现象"
        & npm --workspace frontend run dev
    } else {
        # 纯网页模式：仅 Vite，不起 Electron 桌面端（遮罩/日志复制不可用）
        & $CmdExe /c "npm --workspace frontend exec vite -- --host localhost"
    }
} finally {
    # 用 taskkill /T 整树结束，避免 cmd/npm/node 子进程残留成孤儿占端口
    $Jobs | ForEach-Object { if (!$_.HasExited) { & taskkill /F /T /PID $_.Id *> $null } }
}
