<#
.SYNOPSIS
    MHRS Modül 2 + Modül 3 Docker Compose ortamını hazırlar ve image'ları derler.
#>
[CmdletBinding()]
param(
    [switch]$SkipBuild
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker kurulu değil. Lütfen Windows için Docker Desktop (WSL2) kurun."
}

& docker info *> $null
if ($LASTEXITCODE -ne 0) {
    throw "Docker Engine çalışmıyor. Lütfen Docker Desktop'ı başlatıp hazır olmasını bekleyin."
}

$requiredFiles = @(
    "data\mhrs.db",
    "models\noshow.joblib",
    "config\risk.toml",
    "config\scheduling.toml",
    "compose.yaml",
    "Dockerfile"
)
foreach ($rel in $requiredFiles) {
    $full = Join-Path $Root $rel
    if (-not (Test-Path -LiteralPath $full)) {
        throw "Gerekli dosya eksik: $rel"
    }
}

Write-Host "[1/4] Modül 2 sabit commit ve Docker şablonları hazırlanıyor..." -ForegroundColor Cyan
& powershell -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "bootstrap_module2.ps1") -StageDockerFiles
if ($LASTEXITCODE -ne 0) {
    throw "Modül 2 hazırlığı başarısız oldu."
}

Write-Host "[2/4] Kalıcı Modül 2 veri dizini kontrol ediliyor..." -ForegroundColor Cyan
$m2DataDir = Join-Path $Root "scripts\docker-data\module2\cikti"
New-Item -ItemType Directory -Path $m2DataDir -Force | Out-Null

Write-Host "[3/4] compose.yaml doğrulanıyor..." -ForegroundColor Cyan
& docker compose config --quiet
if ($LASTEXITCODE -ne 0) {
    throw "compose.yaml doğrulaması başarısız."
}

if (-not $SkipBuild) {
    Write-Host "[4/4] Docker image'ları derleniyor (linux/amd64)..." -ForegroundColor Cyan
    & docker compose build
    if ($LASTEXITCODE -ne 0) {
        throw "docker compose build başarısız oldu."
    }
} else {
    Write-Host "[4/4] -SkipBuild nedeniyle build atlandı." -ForegroundColor Yellow
}

Write-Host "[Hazır] Şimdi '.\scripts\docker_up.ps1' ile servisleri başlatabilirsiniz." -ForegroundColor Green
