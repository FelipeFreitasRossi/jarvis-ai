@echo off
cd /d "%~dp0.."
if "%~1"=="" (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0download_voice.ps1"
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0download_voice.ps1" -Voices %*
)
pause
