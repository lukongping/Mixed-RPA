@echo off
title Start Chrome Debug Mode (Port 9222)

rem ============ Find chrome.exe ============
set CHROME=
if exist "G:\App\Chrome\Application\chrome.exe" set CHROME=G:\App\Chrome\Application\chrome.exe
if "%CHROME%"=="" if exist "C:\Program Files\Google\Chrome\Application\chrome.exe" set CHROME=C:\Program Files\Google\Chrome\Application\chrome.exe
if "%CHROME%"=="" if exist "%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe" set CHROME=%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe
if "%CHROME%"=="" if exist "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe" set CHROME=%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe

if "%CHROME%"=="" (
    echo ERROR: chrome.exe not found!
    pause
    exit /b 1
)

rem ============ Create user data dir ============
set PROFILE=%~dp0..\.chrome-debug-profile
if not exist "%PROFILE%" mkdir "%PROFILE%"

rem ============ Start Chrome ============
echo Starting Chrome with remote debugging on port 9222...
echo User profile: %PROFILE%
echo.

start "" "%CHROME%" --remote-debugging-port=9222 --user-data-dir="%PROFILE%" --no-first-run --no-default-browser-check

echo.
echo Chrome launched!
echo In Mixed-RPA: check "Attach to existing browser", use http://127.0.0.1:9222
timeout /t 3 >nul
