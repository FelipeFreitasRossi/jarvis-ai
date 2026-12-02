@echo off
cd /d "%~dp0.."
if "%~1"=="" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0download_model.ps1"
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0download_model.ps1" -Model %1
)
pause
