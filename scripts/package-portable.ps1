param(
    [ValidateSet("Lite", "Full")][string]$Edition = "Full",
    [switch]$SkipInstall,
    [switch]$SkipTests
)
$ErrorActionPreference = "Stop"
# 优先用 $MyInvocation 算路径，避免在某些子环境（REPL/子进程）中 $PSScriptRoot 为空
if ($PSScriptRoot) {
    $ScriptDir = $PSScriptRoot
} else {
    try {
        $ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
    } catch {
        $ScriptDir = Get-Location
    }
}
$Root = Split-Path -Parent (Resolve-Path $ScriptDir).Path
Set-Location $Root
Write-Host "==> Edition: $Edition  |  Root: $Root"
$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (!(Test-Path $Python)) { throw "Run scripts/bootstrap.ps1 first." }
if (!$SkipInstall) { & $Python -m pip install -r .\scripts\packaging-requirements.txt }

# 将 PyInstaller bincache 重定向到项目目录, 避免沙箱对 %LOCALAPPDATA% 的读写限制。
# 直接按项目根目录计算, 单一来源, 不依赖外部传入的环境变量.
$PyInstCache = Join-Path $Root ".pyinstaller-cache"
if (!(Test-Path -LiteralPath $PyInstCache)) { New-Item -ItemType Directory -Force -Path $PyInstCache | Out-Null }
$env:PYINSTALLER_CONFIG_DIR = $PyInstCache

npm --workspace browser-service run build

# 清理旧产物. PyInstaller 输出到当前工作目录 (根目录) 的 dist\ 下
Remove-Item $Root\workflow-service\dist -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $Root\vision-service\dist -Recurse -Force -ErrorAction SilentlyContinue
Remove-Item $Root\dist -Recurse -Force -ErrorAction SilentlyContinue

# 打包 workflow-service (exe 输出到根目录 dist\MixedRpaWorkflow.exe)
& $Python -m PyInstaller --noconfirm --clean .\workflow-service\workflow.spec
$env:MIXED_RPA_EDITION = $Edition
# 打包 vision-service (exe 输出到根目录 dist\MixedRpaVision.exe)
& $Python -m PyInstaller --noconfirm --clean .\vision-service\vision.spec

$Services = Join-Path $Root "frontend\resources\services"
Remove-Item $Services -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force (Join-Path $Services "browser") | Out-Null

# PyInstaller 输出在根目录 dist\, onedir 模式下复制整个目录(含 exe + _internal 依赖)
# 到前端 resources\services\ 下, 启动时无需解压临时目录, 大幅缩短启动耗时
Copy-Item .\dist\MixedRpaWorkflow $Services -Recurse
Copy-Item .\dist\MixedRpaVision $Services -Recurse
Copy-Item .\browser-service\dist\* (Join-Path $Services "browser") -Recurse

# 准备 browser-service 的 node_modules (Playwright + Express)
$Runtime = Join-Path $Root ".runtime-build\browser"
Remove-Item $Runtime -Recurse -Force -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force $Runtime | Out-Null
Copy-Item .\browser-service\package.json $Runtime
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path $Root ".playwright"
npm install --prefix $Runtime --omit=dev --no-workspaces --no-package-lock
Copy-Item (Join-Path $Runtime "node_modules") $Services -Recurse

if ($Edition -eq "Full") {
    # 先确认 OCR 模型存在 (vision-service/models/ch/ 下 det rec cls 各两个文件).
    # 若缺失则调用下载脚本; 下载失败时脚本会给出手动安装指引并 exit 1.
    $downloadScript = Join-Path $ScriptDir "download-ocr-models.ps1"
    if (Test-Path $downloadScript) {
        & $downloadScript -ModelDir (Join-Path $Root "vision-service\models") -Language ch
    }
    $Models = Join-Path $Root "vision-service\models"
    if (Test-Path $Models) { Copy-Item $Models (Join-Path $Services "models") -Recurse -Force }
}

# 构建 Electron 桌面端 (产出 frontend\release\ 目录)
$env:MIXED_RPA_BUILD_EDITION = $Edition
# --- electron-builder 网络/缓存环境准备 ---
# 1. 用国内镜像下载 electron-builder 二进制 (nsis 等)，避免 github 超时
$env:ELECTRON_BUILDER_BINARIES_MIRROR = "https://npmmirror.com/mirrors/electron-builder-binaries/"
# 2. 缓存根目录指到项目内 .electron-builder-cache（含已下载的 nsis-3.0.4.1.7z），
#    避免沙箱/权限环境无法写入 %LOCALAPPDATA%\electron-builder\Cache
$env:ELECTRON_BUILDER_CACHE = Join-Path $Root ".electron-builder-cache\"
# 3. app-builder 解压 nsis 需要 7za，将其加入 PATH（electron-builder 自带的 7zip 缓存）
$SevenZip = Get-ChildItem (Join-Path $env:LOCALAPPDATA "electron-builder\Cache\7zip@1.0.0") -Recurse -Filter 7za.exe -ErrorAction SilentlyContinue | Select-Object -First 1 -ExpandProperty FullName
if ($SevenZip) { $env:PATH = (Split-Path $SevenZip) + ";" + $env:PATH }

# 4. winCodeSign 预解压: 7z 内含 macOS 符号链接 (.dylib), 非管理员 Windows 无法创建,
#    导致 electron-builder 解压报错退出. 这里预解压到缓存目录, 忽略 darwin 符号链接错误
#    (Windows 打包不需要 darwin 文件), electron-builder 发现缓存已存在则跳过下载.
$WinCodeSignCache = Join-Path $Root ".electron-builder-cache\winCodeSign\winCodeSign-2.6.0"
if (!(Test-Path (Join-Path $WinCodeSignCache "rcedit-x64.exe"))) {
    Write-Host "Pre-extracting winCodeSign cache (ignoring darwin symlink errors)..."
    $TmpA7z = Join-Path $env:TEMP "winCodeSign-2.6.0.7z"
    Invoke-WebRequest -Uri "https://npmmirror.com/mirrors/electron-builder-binaries/winCodeSign-2.6.0/winCodeSign-2.6.0.7z" -OutFile $TmpA7z
    New-Item -ItemType Directory -Force $WinCodeSignCache | Out-Null
    $SevenZipExe = Join-Path $Root "node_modules\7zip-bin\win\x64\7za.exe"
    & $SevenZipExe x -y -bd "-o$WinCodeSignCache" $TmpA7z 2>&1 | Out-Null
    Remove-Item $TmpA7z -Force -ErrorAction SilentlyContinue
    if (Test-Path (Join-Path $WinCodeSignCache "rcedit-x64.exe")) {
        Write-Host "winCodeSign cache ready."
    } else {
        throw "winCodeSign extraction failed - rcedit-x64.exe not found"
    }
}

npm --workspace frontend run build
$npmExit = $LASTEXITCODE
if ($npmExit -ne 0) { throw "electron-builder (npm build) failed with exit code $npmExit" }

# ---------- 变量参数显式校验 ----------
# 防御性检查: 任何一步传入值异常都立即给出可读错误, 而不是在 New-Item/Copy-Item 处报 null 参数错误.
if (-not $Root -or -not (Test-Path -LiteralPath $Root)) {
    throw "`$Root is invalid: '$Root'"
}
if (-not $Edition) {
    throw "`$Edition is empty/null, cannot build portable output"
}
$ReleaseDir = Join-Path $Root "frontend\release"
$OutputDir  = Join-Path $Root "dist\portable\$Edition"
Write-Host "==> Release dir source  : $ReleaseDir"
Write-Host "==> Output dir target   : $OutputDir"
# ---------- 图标注入说明 (electron-builder 自动处理, 此处仅文档) ----------
# win.signAndEditExecutable 默认为 true: 打包时 build/icon.ico 自动注入 win-unpacked\Mixed-RPA.exe,
# zip/portable/nsis 三者产物由 electron-builder 同一阶段生成, 图标天然同步.
# ⚠️ 禁止在 NSIS portable exe 上手动 rcedit 改图标: NSIS 会做自完整性校验, 重写 PE 资源会破坏内嵌数据.

# ---------- 创建输出目录并复制产物 ----------
# ⚠️ 此处不得使用 -LiteralPath "$ReleaseDir\*" 或 (Join-Path $ReleaseDir "*"):
# -LiteralPath 会把 '*' 视为字面字符而不是通配符, 导致 0 个文件被匹配 -> 静默失败.
# 使用 -Path 参数 (通配符友好) + 目录级复制: 传整个目录后追加 \*, 保证子文件/子目录全被展开.
New-Item -ItemType Directory -Force -Path $OutputDir | Out-Null
if (Test-Path -LiteralPath $ReleaseDir) {
    Write-Host "Copying release artifacts from '$ReleaseDir' to '$OutputDir' ..."
    Get-ChildItem -LiteralPath $ReleaseDir -Force | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination $OutputDir -Recurse -Force
    }
    Write-Host "Copy done. Removing intermediate frontend\release (avoid duplicate 2+GB copy)..."
    Remove-Item -LiteralPath $ReleaseDir -Recurse -Force -ErrorAction SilentlyContinue
} else {
    Write-Host "WARNING: frontend\release not found at '$ReleaseDir' - skipping copy. Check electron-builder log above."
}
Write-Host "Mixed-RPA $Edition portable artifacts ready at: $OutputDir"
