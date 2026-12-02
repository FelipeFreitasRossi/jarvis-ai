. "$PSScriptRoot\common.ps1"

if (-not (Test-Path $EnvFile)) {
    Copy-Item $EnvExample $EnvFile
    Write-Ok "Criado backend\.env a partir de .env.example"
}

function Set-EnvValue([string]$name, [string]$value) {
    $lines = [System.Collections.Generic.List[string]](Get-Content $EnvFile)
    $found = $false
    for ($i = 0; $i -lt $lines.Count; $i++) {
        if ($lines[$i] -match "^\s*$name\s*=") { $lines[$i] = "$name=$value"; $found = $true }
    }
    if (-not $found) { $lines.Add("$name=$value") }
    # UTF-8 sem BOM
    [System.IO.File]::WriteAllLines($EnvFile, $lines, (New-Object System.Text.UTF8Encoding($false)))
}

Write-Host ""
Write-Host "  Configuracao do J.A.R.V.I.S." -ForegroundColor Cyan
Write-Host "  (pressione Enter para manter o valor atual)" -ForegroundColor DarkGray
Write-Host ""

Write-Host "Qual inteligencia artificial voce quer usar?" -ForegroundColor Cyan
Write-Host "  [1] IA embutida no JARVIS - gratuita, sem programas externos, funciona sem internet (recomendado)"
Write-Host "  [2] OpenAI (paga, requer API Key)"
$choice = Read-Host "Escolha [1]"
if ($choice -ne "2") {
    Set-EnvValue "JARVIS_AI_PROVIDER" "embedded"
    Set-EnvValue "OPENAI_BASE_URL" ""
    Set-EnvValue "OPENAI_API_KEY" ""
    $ramGb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
    $suggest = if ($ramGb -ge 12) { "qwen2.5-3b" } else { "qwen2.5-1.5b" }
    Write-Host "  Modelos: qwen2.5-3b (2.1 GB, melhor) | qwen2.5-1.5b (1.1 GB, mais leve). Sua RAM: $ramGb GB" -ForegroundColor DarkGray
    $model = Read-Host "Modelo [$suggest]"
    if (-not $model) { $model = $suggest }
    Set-EnvValue "JARVIS_LOCAL_MODEL" $model.Trim()
    $dl = Read-Host "Baixar o modelo agora? [S/n]"
    if ($dl -notmatch "^[nN]") { & "$PSScriptRoot\download_model.ps1" -Model $model.Trim() }
    Write-Ok "IA embutida configurada ($model)"
} else {
    Set-EnvValue "JARVIS_AI_PROVIDER" "openai"
    Set-EnvValue "OPENAI_BASE_URL" ""
    $hasKey = [bool](Get-EnvValue "OPENAI_API_KEY" "")
    $prompt = if ($hasKey) { "OpenAI API Key [ja configurada - Enter para manter]" } else { "OpenAI API Key (sk-...)" }
    $secure = Read-Host $prompt -AsSecureString
    $plain = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
    if ($plain) { Set-EnvValue "OPENAI_API_KEY" $plain.Trim(); Write-Ok "API Key salva" }
    $plain = $null
    $current = Get-EnvValue "OPENAI_MODEL" "gpt-4o-mini"
    if ($current -notlike "gpt-*") { $current = "gpt-4o-mini" }
    $model = Read-Host "Modelo de IA [$current]"
    if (-not $model) { $model = $current }
    Set-EnvValue "OPENAI_MODEL" $model.Trim()
}

$defaultDirs = Get-EnvValue "JARVIS_ALLOWED_DIRS" ("$env:USERPROFILE\Desktop;$env:USERPROFILE\Documents;$env:USERPROFILE\Downloads")
Write-Host "Diretorios permitidos atuais: $defaultDirs" -ForegroundColor DarkGray
$dirs = Read-Host "Diretorios permitidos (separados por ';')"
if ($dirs) { Set-EnvValue "JARVIS_ALLOWED_DIRS" $dirs.Trim() }
elseif (-not (Get-EnvValue "JARVIS_ALLOWED_DIRS" "")) { Set-EnvValue "JARVIS_ALLOWED_DIRS" $defaultDirs }

# Restringe o .env ao usuario atual.
try {
    & icacls $EnvFile /inheritance:r /grant:r "$($env:USERNAME):(R,W)" | Out-Null
    Write-Ok "Permissoes do .env restritas ao usuario $env:USERNAME"
} catch { Write-Warn2 "Nao foi possivel restringir as permissoes do .env" }

Write-Host ""
Write-Ok "Configuracao salva em backend\.env"
