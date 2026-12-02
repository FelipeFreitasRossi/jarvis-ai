@echo off
setlocal
title J.A.R.V.I.S. - Instalacao
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install.ps1"
set ERR=%ERRORLEVEL%
echo.
pause
exit /b %ERR%
