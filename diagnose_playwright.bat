@echo off
setlocal
cd /d "%~dp0"
title Diagnose Playwright / Chrome

call "%~dp0select_python.bat"
if errorlevel 1 (
    echo Diagnosis not started because no standard Python is available.
    echo Install standard 64-bit Python 3.13 ^(not free-threaded^), then
    echo run repair_playwright.bat and this diagnosis again.
    pause
    exit /b 1
)

echo Diagnosing Playwright / Chrome launch for the mapper webapp.
echo Interpreter command: %PYCMD%
echo A Chrome window may open briefly with a fresh temporary profile.
echo Your zoho_profile folder is not touched.
echo.
%PYCMD% -u diagnose_playwright.py
set "DIAG_EXIT=%errorlevel%"
echo.
if "%DIAG_EXIT%"=="0" (
    echo Diagnosis finished: all steps passed.
) else (
    echo Diagnosis finished with failures ^(exit code %DIAG_EXIT%^).
    echo Share this whole window output.
)
echo.
pause
exit /b %DIAG_EXIT%
