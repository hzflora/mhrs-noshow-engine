<#
.SYNOPSIS
    MHRS Modül 2 + Modül 3 + Streamlit Docker Compose servislerini başlatır.
#>
[CmdletBinding()]
param()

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

$m2DataDir = Join-Path $Root "scripts\docker-data\module2\cikti"
New-Item -ItemType Directory -Path $m2DataDir -Force | Out-Null

Write-Host "[Başlat] Docker Compose servisleri ayağa kaldırılıyor..." -ForegroundColor Cyan
& docker compose up -d
if ($LASTEXITCODE -ne 0) {
    throw "docker compose up -d başarısız oldu."
}

Write-Host ""
Write-Host "Servisler başlatıldı (yalnız 127.0.0.1):" -ForegroundColor Green
Write-Host "  - Modül 3 FastAPI : http://127.0.0.1:8000/docs"
Write-Host "  - Modül 2 FastAPI : http://127.0.0.1:8001/docs"
Write-Host "  - Streamlit UI    : http://127.0.0.1:8501"
Write-Host ""
& docker compose ps
