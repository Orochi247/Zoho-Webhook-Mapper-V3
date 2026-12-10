@echo off
setlocal
cd /d "%~dp0"
title Repair Playwright / greenlet

rem Use the same standard (non-free-threading) interpreter as
rem start_webapp.bat: py -3.13, py -3.12, py -3.11, then py -3/python.
call "%~dp0select_python.bat"
if errorlevel 1 (
    echo Repair not started. Install standard 64-bit Python 3.13
    echo ^(not the free-threaded build^), then run this script again.
    pause
    exit /b 1
)

echo Repairing Playwright / greenlet for the mapper webapp.
echo Interpreter command: %PYCMD%
echo.
%PYCMD% -c "import platform, sys; print('Python executable:', sys.executable); print('Python version:', sys.version); print('Architecture:', platform.architecture()[0], platform.machine()); print('Free-threading build:', ('free-threading' in sys.version.lower()) or sys.executable.lower().endswith('t.exe') or (hasattr(sys, '_is_gil_enabled') and not sys._is_gil_enabled()))"
if errorlevel 1 goto :python_failed

echo.
echo Reinstalling greenlet and playwright with that interpreter...
echo This can take a minute. Do not close this window.
echo.
%PYCMD% -m pip install --upgrade --force-reinstall greenlet playwright
if errorlevel 1 goto :pip_failed

echo.
echo Verifying Playwright import...
%PYCMD% -c "from playwright.sync_api import sync_playwright; print('Playwright import OK')"
if errorlevel 1 goto :import_failed

echo.
echo SUCCESS: Playwright import OK.
echo Close this window, then run start_webapp.bat again.
echo.
pause
exit /b 0

:python_failed
echo.
echo FAILED: Could not run the Python interpreter shown above.
echo Share this whole window output, including the Python path,
echo version and architecture if shown.
echo.
pause
exit /b 1

:pip_failed
echo.
echo FAILED: pip could not reinstall greenlet/playwright.
echo If pip says there is no matching greenlet wheel, share the
echo Python version and architecture printed at the top of this window,
echo plus the pip error lines.
echo.
pause
exit /b 1

:import_failed
echo.
echo FAILED: Packages installed, but Playwright still does not import.
echo Share this whole window output, including the Python path,
echo version, architecture and the import error.
echo.
pause
exit /b 1
