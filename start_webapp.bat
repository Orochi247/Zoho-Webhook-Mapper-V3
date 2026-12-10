@echo off
setlocal
cd /d "%~dp0"
title Zoho Webhook Mapper Webapp

call "%~dp0select_python.bat"
if errorlevel 1 (
    echo Webapp not started.
    pause
    exit /b 1
)

echo Using Python command: %PYCMD%
%PYCMD% mapper_webapp.py

echo.
echo Webapp stopped. If an error is shown above, keep this window open and share it.
pause
