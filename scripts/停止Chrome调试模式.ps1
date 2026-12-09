# Mixed-RPA - 停止 Chrome 调试模式
# 双击运行（或右键 -> 使用 PowerShell 运行）

$DebugPort = 9222

Write-Host "============================================" -ForegroundColor Cyan
Write-Host "  Mixed-RPA - 停止 Chrome 调试模式" -ForegroundColor Cyan
Write-Host "============================================" -ForegroundColor Cyan
Write-Host ""

# 方式1：通过端口找到进程并结束
$Conns = Get-NetTCPConnection -LocalPort $DebugPort -ErrorAction SilentlyContinue
if ($Conns) {
    $Pids = $Conns | Select-Object -ExpandProperty OwningProcess -Unique
    foreach ($pid in $Pids) {
        Write-Host "[信息] 找到占用端口 $DebugPort 的进程 PID: $pid" -ForegroundColor Yellow
        try {
            Stop-Process -Id $pid -Force -ErrorAction Stop
            Write-Host "[成功] 已结束进程 PID: $pid" -ForegroundColor Green
        } catch {
            Write-Host "[警告] 无法结束进程 $pid，可能需要管理员权限" -ForegroundColor Red
        }
    }
} else {
    Write-Host "[信息] 端口 $DebugPort 未被占用，无需操作" -ForegroundColor Gray
}

# 方式2：兜底 - 结束所有带 --remote-debugging-port=9222 参数的 Chrome
$DebugChromes = Get-CimInstance Win32_Process -Filter "name='chrome.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -like "*--remote-debugging-port=9222*" }

if ($DebugChromes) {
    foreach ($proc in $DebugChromes) {
        try {
            Stop-Process -Id $proc.ProcessId -Force -ErrorAction Stop
            Write-Host "[成功] 已结束调试模式 Chrome (PID: $($proc.ProcessId))" -ForegroundColor Green
        } catch {
            # 可能已经被方式1结束了，忽略
        }
    }
}

Write-Host ""
Write-Host "[完成] 已停止所有调试模式的 Chrome。" -ForegroundColor Green
Write-Host "       注意：只会关闭带 --remote-debugging-port=9222 参数启动的 Chrome，"
Write-Host "       不会影响你正常使用的浏览器。"
Write-Host ""
Read-Host "按回车键关闭此窗口"
