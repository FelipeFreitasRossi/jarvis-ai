@echo off
setlocal
title J.A.R.V.I.S. - Encerramento
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\stop.ps1"
exit /b %ERRORLEVEL%
