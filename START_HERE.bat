@echo off
setlocal
cd /d "%~dp0"
title Zoho Webhook Mapper

rem Keep the folder clean: only START_HERE.bat stays visible.
attrib +h app >nul 2>nul
attrib +h mapper_webapp.py VERSION README.md .gitignore >nul 2>nul
attrib +h zoho_profile runs update_backup >nul 2>nul
attrib +h failed_rows.txt extra_rows.txt >nul 2>nul

rem One launcher for everything: select standard Python, set up/repair
rem Playwright only if needed, diagnose on request, then start the webapp.
rem Playwright crashes on free-threaded Python (python3.14t.exe), so those
rem builds are never selected. Preference: py -3.13, py -3.12, py -3.11,
rem then py -3 / python only if not free-threading.

set "MODE=start"
if /I "%~1"=="diagnose" set "MODE=diagnose"
if /I "%~1"=="--diagnose" set "MODE=diagnose"

set "PYCMD="
set "SAW_FREETHREADING="

where py >nul 2>nul
if not errorlevel 1 (
    for %%V in (3.13 3.12 3.11) do (
        if not defined PYCMD call :try_candidate "py -%%V"
    )
    if not defined PYCMD call :try_candidate "py -3"
)
if not defined PYCMD call :try_candidate "python"
if defined PYCMD goto :python_ready

echo.
if defined SAW_FREETHREADING (
    echo ERROR: Only a free-threading Python build was found.
    echo Playwright crashes on the Python 3.14 free-threading build
    echo ^(python3.14t.exe^) when its driver starts.
) else (
    echo ERROR: No suitable standard Python was found.
)
echo.
echo Install standard 64-bit Python 3.13 ^(not the free-threaded build^)
echo from python.org, then double-click START_HERE.bat again.
echo.
where py >nul 2>nul
if not errorlevel 1 (
    echo Installed Pythons reported by the py launcher ^(py -0p^):
    py -0p
    echo.
)
pause
exit /b 1

:python_ready
rem Old installs may not have app\ yet: the root bootstrap downloads it.
set "WEBAPP=app\mapper_webapp.py"
if not exist app\mapper_webapp.py set "WEBAPP=mapper_webapp.py"

echo Using Python command: %PYCMD%
echo.

if "%MODE%"=="diagnose" goto :diagnose

rem Auto-update: check GitHub for a newer VERSION and offer to install.
rem Offline or declined simply continues. Set MAPPER_NO_UPDATE=1 to skip.
if not "%MAPPER_NO_UPDATE%"=="1" (
    %PYCMD% -u %WEBAPP% --check-update
    if exist START_HERE.bat.new (
        echo Applying launcher update and restarting...
        copy /y START_HERE.bat.new START_HERE.bat >nul
        del START_HERE.bat.new
        call START_HERE.bat %*
        exit /b %errorlevel%
    )
    echo.
)

rem Fast setup check: installs/repairs greenlet + playwright only if the
rem Playwright import is missing or broken.
%PYCMD% -u %WEBAPP% --setup
if errorlevel 1 (
    echo.
    echo Setup did not finish. Share this whole window output.
    pause
    exit /b 1
)

echo.
echo Starting Zoho Webhook Mapper...
%PYCMD% %WEBAPP%

echo.
echo Webapp stopped. If an error is shown above, keep this window open
echo and share it. For full diagnosis, run: START_HERE.bat diagnose
pause
exit /b 0

:diagnose
echo Running setup check plus full Playwright / Chrome diagnosis.
echo A Chrome window may open briefly with a fresh temporary profile.
echo Your zoho_profile folder is not touched.
echo.
%PYCMD% -u %WEBAPP% --diagnose
set "DIAG_EXIT=%errorlevel%"
echo.
if "%DIAG_EXIT%"=="0" (
    echo Diagnosis finished: all steps passed.
    echo Double-click START_HERE.bat to start the mapper.
) else (
    echo Diagnosis finished with failures ^(exit code %DIAG_EXIT%^).
    echo Share this whole window output.
)
echo.
pause
exit /b %DIAG_EXIT%

:try_candidate
rem %~1 is a command such as: py -3.13
rem Check exits 0 for standard CPython, 2 for free-threading.
%~1 -c "import sys; ft=('free-threading' in sys.version.lower()) or sys.executable.lower().endswith('t.exe') or (hasattr(sys, '_is_gil_enabled') and not sys._is_gil_enabled()); raise SystemExit(2 if ft else 0)" >nul 2>nul
set "TRY_RC=%errorlevel%"
if "%TRY_RC%"=="0" set "PYCMD=%~1"
if "%TRY_RC%"=="2" set "SAW_FREETHREADING=1"
exit /b 0
