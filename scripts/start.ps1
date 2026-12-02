. "$PSScriptRoot\common.ps1"

if (-not (Test-Path $VenvPy)) { Write-Err "Ambiente nao instalado. Execute install.bat primeiro."; exit 1 }
if (-not (Test-Path (Join-Path $Frontend "node_modules"))) { Write-Err "Frontend nao instalado. Execute install.bat primeiro."; exit 1 }
if (-not (Test-Path $EnvFile)) { Copy-Item $EnvExample $EnvFile; Write-Warn2 "backend\.env criado sem API Key. Rode setup_env.bat para configurar a IA." }

# Evita instancias duplicadas.
if (Test-Path $PidFile) {
    $alive = @(Get-Content $PidFile -Raw | ConvertFrom-Json | Where-Object { Get-Process -Id $_.pid -ErrorAction SilentlyContinue })
    if ($alive.Count -gt 0) { Write-Warn2 "O JARVIS ja parece estar em execucao. Use stop.bat antes de iniciar novamente."; exit 1 }
    Remove-Item $PidFile -Force
}

New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$port = Get-EnvValue "JARVIS_PORT" "8765"

Write-Step "Iniciando backend (porta $port)"
$backend = Start-Process -FilePath $VenvPy -ArgumentList "-m", "app.main" -WorkingDirectory $Backend `
    -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $LogDir "backend.out.log") -RedirectStandardError (Join-Path $LogDir "backend.err.log")

Write-Step "Iniciando frontend (porta 5173)"
$env:JARVIS_BACKEND_URL = "http://127.0.0.1:$port"
$frontend = Start-Process -FilePath "cmd.exe" -ArgumentList "/c", "npm.cmd run dev" -WorkingDirectory $Frontend `
    -WindowStyle Hidden -PassThru `
    -RedirectStandardOutput (Join-Path $LogDir "frontend.out.log") -RedirectStandardError (Join-Path $LogDir "frontend.err.log")

# Registra PID + horario de inicio: o stop.bat so encerra exatamente estes processos.
@(
    @{ name = "backend";  pid = $backend.Id;  started = $backend.StartTime.ToString("o") },
    @{ name = "frontend"; pid = $frontend.Id; started = $frontend.StartTime.ToString("o") }
) | ConvertTo-Json | Set-Content -Path $PidFile -Encoding UTF8

# Verifica se os servicos realmente responderam (nao basta ter iniciado).
function Wait-Http([string]$url, [int]$seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        try { $r = Invoke-WebRequest -Uri $url -UseBasicParsing -TimeoutSec 2; if ($r.StatusCode -eq 200) { return $true } } catch { }
        Start-Sleep -Milliseconds 700
    }
    return $false
}

$okBackend = Wait-Http "http://127.0.0.1:$port/api/health" 40
if ($okBackend) { Write-Ok "Backend respondendo em http://127.0.0.1:$port" }
else { Write-Err "Backend nao respondeu. Veja data\logs\backend.err.log"; }

$okFrontend = Wait-Http "http://127.0.0.1:5173" 60
if ($okFrontend) { Write-Ok "Interface disponivel em http://127.0.0.1:5173" }
else { Write-Err "Frontend nao respondeu. Veja data\logs\frontend.err.log" }

if ($okBackend -and $okFrontend) {
    if ($args -notcontains "--no-browser") { Start-Process "http://127.0.0.1:5173" }
    Write-Host ""
    Write-Host "  JARVIS operacional. Para encerrar, execute stop.bat." -ForegroundColor Green
    exit 0
}
exit 1
