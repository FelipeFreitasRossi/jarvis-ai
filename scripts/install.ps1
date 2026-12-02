. "$PSScriptRoot\common.ps1"

Write-Host ""
Write-Host "  J.A.R.V.I.S. AI - instalador" -ForegroundColor Cyan
Write-Host ""

# ---- Python 3.12+ ------------------------------------------------------------
Write-Step "Verificando Python 3.12+"
$python = $null
foreach ($cand in @(@("py", "-3.13"), @("py", "-3.12"), @("python"))) {
    try {
        $exe = $cand[0]; $args_ = @(); if ($cand.Length -gt 1) { $args_ = $cand[1..($cand.Length-1)] }
        $ver = & $exe @args_ -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
        if ($LASTEXITCODE -eq 0 -and $ver) {
            $parts = $ver.Trim().Split(".")
            if ([int]$parts[0] -eq 3 -and [int]$parts[1] -ge 12) { $python = $cand; break }
        }
    } catch { }
}
if (-not $python) {
    Write-Err "Python 3.12 ou superior nao encontrado. Instale em https://www.python.org/downloads/ (marque 'Add to PATH')."
    exit 1
}
Write-Ok ("Python encontrado: " + ($python -join " "))

# ---- Node.js 18+ -------------------------------------------------------------
Write-Step "Verificando Node.js 18+"
try { $nodeVer = (& node --version).Trim().TrimStart("v") } catch { $nodeVer = $null }
if (-not $nodeVer -or [int]($nodeVer.Split(".")[0]) -lt 18) {
    Write-Err "Node.js 18 ou superior nao encontrado. Instale a versao LTS em https://nodejs.org/"
    exit 1
}
Write-Ok "Node.js $nodeVer"

# ---- Ambiente virtual e dependencias Python ----------------------------------
Write-Step "Criando ambiente virtual do backend"
if (-not (Test-Path $VenvPy)) {
    $exe = $python[0]; $args_ = @(); if ($python.Length -gt 1) { $args_ = $python[1..($python.Length-1)] }
    & $exe @args_ -m venv (Join-Path $Backend ".venv")
    if ($LASTEXITCODE -ne 0) { Write-Err "Falha ao criar o ambiente virtual."; exit 1 }
}
Write-Ok "Ambiente virtual pronto"

Write-Step "Instalando dependencias Python"
& $VenvPy -m pip install --upgrade pip --disable-pip-version-check -q
& $VenvPy -m pip install -r (Join-Path $Backend "requirements.txt") --disable-pip-version-check
if ($LASTEXITCODE -ne 0) { Write-Err "Falha ao instalar dependencias Python."; exit 1 }
Write-Ok "Dependencias Python instaladas"

# ---- Dependencias do frontend ------------------------------------------------
Write-Step "Instalando dependencias do frontend (npm)"
Push-Location $Frontend
try {
    & npm.cmd install --no-fund --no-audit
    if ($LASTEXITCODE -ne 0) { Write-Err "Falha no npm install."; exit 1 }
} finally { Pop-Location }
Write-Ok "Dependencias do frontend instaladas"

# ---- IA embutida (gratuita, roda dentro do JARVIS) ----------------------------
Write-Step "Instalando o motor de IA (llama.cpp oficial, gratuito, compativel com qualquer processador)"
Push-Location $Backend
try { & $VenvPy -m app.cli_download runtime; $rt = $LASTEXITCODE } finally { Pop-Location }
if ($rt -ne 0) {
    Write-Warn2 "Motor de IA nao instalado agora. Instale depois em Configuracoes -> Inteligencia artificial -> Instalar motor."
} else {
    & "$PSScriptRoot\download_model.ps1"
    if ($LASTEXITCODE -ne 0) { Write-Warn2 "Modelo nao baixado agora. Baixe depois em Configuracoes ou com scripts\download_model.bat." }
}

# ---- Voz neural local (reserva gratuita, sem internet) ------------------------
Write-Step "Instalando a voz neural local (Piper)"
& $VenvPy -m pip install "piper-tts>=1.6" --disable-pip-version-check -q
if ($LASTEXITCODE -ne 0) { Write-Warn2 "Piper nao instalado. O JARVIS continua com a voz online e a do navegador." }
else { Write-Ok "Piper instalado" }
& "$PSScriptRoot\download_voice.ps1"
if ($LASTEXITCODE -ne 0) { Write-Warn2 "Voz local nao baixada agora. Rode scripts\download_voice.bat depois." }

# ---- Configuracao ------------------------------------------------------------
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
if (-not (Test-Path $EnvFile)) {
    Write-Step "Nenhum backend\.env encontrado. Iniciando configuracao."
    & "$PSScriptRoot\setup_env.ps1"
} else {
    Write-Ok "backend\.env ja existe (use setup_env.bat para alterar)"
}

Write-Host ""
Write-Host "  Instalacao concluida. Execute start.bat para iniciar o JARVIS." -ForegroundColor Green
