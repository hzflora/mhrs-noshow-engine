<#
.SYNOPSIS
    MHRS Docker Compose servislerini model ve veritabanlarını koruyarak durdurur.
.DESCRIPTION
    Model, veritabanı veya hazırlık dosyalarını silmez (`-v` kullanılmaz).
#>
[CmdletBinding()]
param()

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    throw "Docker kurulu değil."
}
& docker info *> $null
if ($LASTEXITCODE -ne 0) {
    throw "Docker Engine çalışmıyor."
}

Write-Host "[Durdur] Container'lar kapatılıyor (veri ve modeller korunur)..." -ForegroundColor Cyan
& docker compose down
if ($LASTEXITCODE -ne 0) {
    throw "docker compose down başarısız oldu."
}

Write-Host "[Tamam] Servisler durduruldu. data/, models/ ve scripts/docker-data/ korundu." -ForegroundColor Green
