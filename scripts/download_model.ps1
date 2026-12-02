param([string]$Model = "")
. "$PSScriptRoot\common.ps1"

# Modelo de IA gratuito (Qwen2.5, licenca Apache 2.0) para a IA embutida do JARVIS.
$Models = @{
    "qwen2.5-3b"   = @{ File = "qwen2.5-3b-instruct-q4_k_m.gguf";   Url = "https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/main/qwen2.5-3b-instruct-q4_k_m.gguf";   Size = "2.1 GB" }
    "qwen2.5-1.5b" = @{ File = "qwen2.5-1.5b-instruct-q4_k_m.gguf"; Url = "https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/qwen2.5-1.5b-instruct-q4_k_m.gguf"; Size = "1.1 GB" }
}

if (-not $Model) {
    # Escolhe pelo tamanho da memoria RAM.
    $ramGb = [math]::Round((Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB)
    $Model = if ($ramGb -ge 12) { "qwen2.5-3b" } else { "qwen2.5-1.5b" }
    Write-Ok "Memoria RAM: $ramGb GB -> modelo $Model"
}
if (-not $Models.ContainsKey($Model)) { Write-Err "Modelo desconhecido: $Model (use qwen2.5-3b ou qwen2.5-1.5b)"; exit 1 }

$info = $Models[$Model]
$dir = Join-Path $DataDir "models"
New-Item -ItemType Directory -Force -Path $dir | Out-Null
$dest = Join-Path $dir $info.File
if ((Test-Path $dest) -and (Get-Item $dest).Length -gt 100MB) { Write-Ok "Modelo $Model ja baixado"; exit 0 }

Write-Step "Baixando o modelo de IA $Model ($($info.Size)). Se a conexao cair, ele continua de onde parou."
if (-not (Test-Path $VenvPy)) { Write-Err "Ambiente nao instalado. Rode install.bat."; exit 1 }
Push-Location $Backend
try {
    & $VenvPy -m app.cli_download model $Model
    $code = $LASTEXITCODE
} finally { Pop-Location }
if ($code -ne 0) {
    Write-Warn2 "Rode este script de novo para continuar o download, ou baixe pelo navegador:"
    Write-Host "     $($info.Url)" -ForegroundColor DarkGray
    Write-Warn2 "Depois clique em 'Importar do Downloads' em Painel -> Configuracoes -> Inteligencia artificial."
    exit 1
}
Write-Ok "Modelo de IA pronto em data\models"
