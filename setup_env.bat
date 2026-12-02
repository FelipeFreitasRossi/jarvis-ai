@echo off
setlocal
title J.A.R.V.I.S. - Configuracao
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup_env.ps1"
echo.
pause
exit /b %ERRORLEVEL%
