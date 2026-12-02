param([string[]]$Voices = @("faber"))
. "$PSScriptRoot\common.ps1"

# Vozes neurais locais gratuitas (Piper) em portugues do Brasil: faber, cadu, jeff (~63 MB cada).
# Uso: download_voice.bat            -> baixa a faber
#      download_voice.bat cadu jeff  -> baixa outras
if (-not (Test-Path $VenvPy)) { Write-Err "Ambiente nao instalado. Rode install.bat."; exit 1 }
Push-Location $Backend
try {
    foreach ($v in $Voices) {
        $v = $v.ToLower()
        if ($v -notin @("faber", "cadu", "jeff")) { Write-Warn2 "Voz desconhecida: $v (use faber, cadu ou jeff)"; continue }
        Write-Step "Baixando a voz local '$v' (~63 MB)"
        & $VenvPy -m app.cli_download voice $v
        if ($LASTEXITCODE -ne 0) { exit 1 }
    }
} finally { Pop-Location }
Write-Ok "Vozes locais em data\voices"
