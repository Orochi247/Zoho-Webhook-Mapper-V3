@echo off
rem Shared interpreter selection for the mapper webapp scripts.
rem Sets PYCMD to a standard (GIL) CPython command and returns 0.
rem Playwright crashes at driver start on free-threaded Python builds
rem (for example python3.14t.exe), so those are never selected.
rem Preference: py -3.13, py -3.12, py -3.11, then py -3, then python,
rem each only if it is not a free-threading build.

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
if defined PYCMD exit /b 0

echo.
if defined SAW_FREETHREADING (
    echo ERROR: Only a free-threading Python build was found.
    echo Playwright crashes on the Python 3.14 free-threading build
    echo ^(python3.14t.exe^) when its driver starts, with exit code
    echo 3221225477 / -1073741819 ^(0xC0000005^).
) else (
    echo ERROR: No suitable standard Python 3.11-3.13 was found.
)
echo.
echo Install standard 64-bit Python 3.13 ^(not the free-threaded build^)
echo from python.org, then run this script again. These scripts will
echo automatically prefer py -3.13, then py -3.12, then py -3.11.
echo.
where py >nul 2>nul
if not errorlevel 1 (
    echo Installed Pythons reported by the py launcher ^(py -0p^):
    py -0p
    echo.
)
exit /b 1

:try_candidate
rem %~1 is a command such as: py -3.13
rem Check exits 0 for standard CPython, 2 for free-threading.
%~1 -c "import sys; ft=('free-threading' in sys.version.lower()) or sys.executable.lower().endswith('t.exe') or (hasattr(sys, '_is_gil_enabled') and not sys._is_gil_enabled()); raise SystemExit(2 if ft else 0)" >nul 2>nul
set "TRY_RC=%errorlevel%"
if "%TRY_RC%"=="0" set "PYCMD=%~1"
if "%TRY_RC%"=="2" set "SAW_FREETHREADING=1"
exit /b 0
