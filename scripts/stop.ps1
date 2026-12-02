. "$PSScriptRoot\common.ps1"

if (-not (Test-Path $PidFile)) { Write-Warn2 "Nenhum processo registrado pelo JARVIS."; exit 0 }

$entries = Get-Content $PidFile -Raw | ConvertFrom-Json
foreach ($e in @($entries)) {
    $proc = Get-Process -Id $e.pid -ErrorAction SilentlyContinue
    if (-not $proc) { Write-Ok "$($e.name) ja estava encerrado"; continue }

    # Protecao contra reutilizacao de PID: confere o horario de inicio.
    $expected = [datetime]::Parse($e.started)
    if ([math]::Abs(($proc.StartTime - $expected).TotalSeconds) -gt 2) {
        Write-Warn2 "PID $($e.pid) pertence a outro processo agora; ignorado por seguranca."
        continue
    }
    # /T encerra a arvore (ex.: cmd -> npm -> node do Vite) apenas deste processo.
    & taskkill.exe /PID $e.pid /T /F | Out-Null
    Write-Ok "$($e.name) encerrado (PID $($e.pid))"
}
Remove-Item $PidFile -Force
Write-Host "  Todos os servicos iniciados pelo JARVIS foram encerrados." -ForegroundColor Green
