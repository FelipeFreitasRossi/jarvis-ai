$ErrorActionPreference = "Stop"
$Root     = Split-Path -Parent $PSScriptRoot
$Backend  = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$DataDir  = Join-Path $Root "data"
$LogDir   = Join-Path $DataDir "logs"
$PidFile  = Join-Path $DataDir "jarvis.pids.json"
$VenvPy   = Join-Path $Backend ".venv\Scripts\python.exe"
$EnvFile  = Join-Path $Backend ".env"
$EnvExample = Join-Path $Backend ".env.example"

function Write-Step($msg) { Write-Host "[JARVIS] $msg" -ForegroundColor Cyan }
function Write-Ok($msg)   { Write-Host "  OK  $msg" -ForegroundColor Green }
function Write-Warn2($msg){ Write-Host "  !!  $msg" -ForegroundColor Yellow }
function Write-Err($msg)  { Write-Host "  XX  $msg" -ForegroundColor Red }

function Get-EnvValue([string]$name, [string]$default) {
    if (-not (Test-Path $EnvFile)) { return $default }
    foreach ($line in Get-Content $EnvFile) {
        if ($line -match "^\s*$name\s*=\s*(.*)$") {
            $v = $Matches[1].Trim()
            if ($v) { return $v }
        }
    }
    return $default
}
