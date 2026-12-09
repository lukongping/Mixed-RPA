@echo off
chcp 65001 >nul
setlocal EnableDelayedExpansion

echo ============================================
echo   Mixed-RPA 一键打包脚本
echo ============================================
echo:

cd /d "%~dp0\.."
set "ROOT=%CD%"

rem ===== [1/5] 配置国内下载镜像 =====
echo [1/5] 配置国内下载镜像...
call npm config set registry https://registry.npmmirror.com/ 2>nul
set "PLAYWRIGHT_DOWNLOAD_HOST=https://npmmirror.com/mirrors/playwright"
set "ELECTRON_MIRROR=https://npmmirror.com/mirrors/electron/"
set "PUPPETEER_DOWNLOAD_HOST=https://npmmirror.com/mirrors"
set "ELECTRON_SKIP_BINARY_DOWNLOAD="
rem 将各类缓存重定向到项目目录, 避免沙箱限制 C:\Users\lu\AppData\Local
set "ELECTRON_BUILDER_CACHE=%ROOT%\.electron-builder-cache"
set "ELECTRON_CACHE=%ROOT%\.electron-cache"
rem PYINSTALLER_CONFIG_DIR 由 scripts\package-portable.ps1 内部统一计算并设置, 此处无需重复
rem 关键: NSIS / nsis-resources 等 electron-builder 依赖的二进制走国内镜像, 避免 github.com 超时
set "ELECTRON_BUILDER_BINARIES_MIRROR=https://npmmirror.com/mirrors/electron-builder-binaries/"
echo         npm registry : https://registry.npmmirror.com/
echo         Playwright   : https://npmmirror.com/mirrors/playwright
echo         Electron     : https://npmmirror.com/mirrors/electron/
echo         NSIS/binaries: https://npmmirror.com/mirrors/electron-builder-binaries/
echo:

rem ===== [2/5] 检查 Python 虚拟环境 =====
if exist "%ROOT%\.venv\Scripts\python.exe" goto :venv_ok
echo [2/5] Python 虚拟环境不存在, 正在初始化...
echo         创建 venv + 安装 pip 依赖 + npm 包, 请耐心等待...
echo         已跳过 Playwright 浏览器下载, 复用系统 Chrome
echo:
powershell -ExecutionPolicy Bypass -File "%ROOT%\scripts\bootstrap.ps1" -SkipPlaywright
if errorlevel 1 goto :init_fail
goto :venv_done
:venv_ok
echo [2/5] Python 虚拟环境已就绪
:venv_done

rem ===== [3/5] 检查 npm 依赖 =====
echo:
if exist "%ROOT%\node_modules" goto :npm_ok
echo [3/5] 安装 npm 依赖...
call npm install
if errorlevel 1 goto :npm_fail
goto :npm_done
:npm_ok
echo [3/5] npm 依赖已就绪
:npm_done

rem ===== 检查 Electron 二进制 =====
if exist "%ROOT%\node_modules\electron\dist\electron.exe" goto :electron_ok
echo         正在补下 Electron 二进制...
call npm install
:electron_ok

rem ===== 菜单 =====
echo:
echo ============================================
echo   请选择打包方式:
echo   [1] 便携版 Portable  推荐 双击即用
echo   [2] 安装版 NSIS Installer 向导安装
echo   [3] 全部生成 便携版+安装版+ZIP
echo   [4] Full 版便携版 含 PaddleOCR 体积大
echo ============================================
set "choice="
set /p "choice=请输入选项 (1-4): "

if "%choice%"=="1" goto :portable_lite
if "%choice%"=="2" goto :installer
if "%choice%"=="3" goto :all
if "%choice%"=="4" goto :portable_full
echo 无效选项, 退出.
pause
exit /b 1

rem ===== 初始化失败 =====
:init_fail
echo:
echo [错误] 环境初始化失败! 请检查 Python 3.11+ 和 Node.js 20+ 是否已安装.
pause
exit /b 1

rem ===== npm 失败 =====
:npm_fail
echo [错误] npm install 失败!
pause
exit /b 1

rem ============================================================
rem 1. 便携版 Lite
rem ============================================================
:portable_lite
echo:
echo [4/5] 开始构建 Lite 便携版...
echo         输出: dist\portable\Lite\
echo:
powershell -ExecutionPolicy Bypass -File "%ROOT%\scripts\build.ps1" -Edition Lite -SkipInstall
if errorlevel 1 goto :build_fail
goto :done

rem ============================================================
rem 2. 安装版 - 临时启用 nsis target
rem ============================================================
:installer
echo:
echo [4/5] 开始构建安装版...
echo         临时启用 nsis target...
echo:
call :enable_nsis
if errorlevel 1 goto :restore_pkg
powershell -ExecutionPolicy Bypass -File "%ROOT%\scripts\build.ps1" -Edition Lite -SkipInstall
if errorlevel 1 (
    call :restore_pkg
    goto :build_fail
)
call :restore_pkg
goto :done

rem ============================================================
rem 3. 全部生成
rem ============================================================
:all
echo:
echo [4/5] 开始构建全部版本 (nsis + portable + zip)...
echo:
call :enable_all_targets
if errorlevel 1 goto :restore_pkg
powershell -ExecutionPolicy Bypass -File "%ROOT%\scripts\build.ps1" -Edition Lite -SkipInstall
if errorlevel 1 (
    call :restore_pkg
    goto :build_fail
)
call :restore_pkg
goto :done

rem ============================================================
rem 4. Full 版便携版
rem ============================================================
:portable_full
echo:
echo [4/5] 开始构建 Full 便携版...
echo         输出: dist\portable\Full\
echo         包含 PaddleOCR 模型, 体积约 1GB+
echo:
powershell -ExecutionPolicy Bypass -File "%ROOT%\scripts\build.ps1" -Edition Full -SkipInstall
if errorlevel 1 goto :build_fail
goto :done

rem ===== 子过程: 启用 NSIS =====
:enable_nsis
powershell -ExecutionPolicy Bypass -File "%ROOT%\scripts\set-win-target.ps1" -Target nsis
exit /b %errorlevel%

rem ===== 子过程: 启用全部 target =====
:enable_all_targets
powershell -ExecutionPolicy Bypass -File "%ROOT%\scripts\set-win-target.ps1" -Target "nsis,portable,zip"
exit /b %errorlevel%

rem ===== 子过程: 恢复 package.json =====
:restore_pkg
powershell -ExecutionPolicy Bypass -File "%ROOT%\scripts\set-win-target.ps1" -Target "portable,zip" -RemoveNsis
goto :eof

rem ============================================================
rem 构建失败
rem ============================================================
:build_fail
echo:
echo [错误] 构建失败! 请查看上方日志定位问题.
echo:
pause
exit /b 1

rem ============================================================
rem 完成
rem ============================================================
:done
echo:
echo [5/5] 打包流程结束!
echo:
echo ============================================
echo   打包完成! 输出目录:
if exist "%ROOT%\frontend\release\Mixed-RPA*.exe" (
    dir /b "%ROOT%\frontend\release\Mixed-RPA*.exe" 2>nul
)
if exist "%ROOT%\dist\portable" (
    for /d %%D in ("%ROOT%\dist\portable\*") do echo   %%D\
)
echo ============================================
echo:
pause
