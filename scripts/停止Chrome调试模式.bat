@echo off
title Stop Chrome Debug Mode

echo Stopping Chrome with remote debugging port 9222...

rem Kill process using port 9222
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":9222 " ^| findstr LISTENING') do (
    echo Killing PID %%a
    taskkill /PID %%a /F /T >nul 2>&1
)

echo Done.
timeout /t 2 >nul
