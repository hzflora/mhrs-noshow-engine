<#
.SYNOPSIS
    MHRS Docker Compose servis durumunu ve HTTP sağlık uç noktalarını kontrol eder.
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

& docker compose ps

$endpoints = @(
    @{ Name = "Modül 2 Ana UI"; Url = "http://127.0.0.1:8501/" },
    @{ Name = "Modül 3 UI"; Url = "http://127.0.0.1:8502/_stcore/health" },
    @{ Name = "Modül 3 API"; Url = "http://127.0.0.1:8000/health" },
    @{ Name = "Modül 2 API"; Url = "http://127.0.0.1:8001/saglik" }
)

Write-Host ""
Write-Host "HTTP Sağlık Kontrolleri:" -ForegroundColor Cyan
foreach ($ep in $endpoints) {
    try {
        $resp = Invoke-WebRequest -Uri $ep.Url -TimeoutSec 5 -UseBasicParsing
        Write-Host ("  [OK]   {0,-14} -> HTTP {1} ({2})" -f $ep.Name, $resp.StatusCode, $ep.Url) -ForegroundColor Green
    } catch {
        Write-Host ("  [HATA] {0,-14} -> Erişilemiyor ({1})" -f $ep.Name, $ep.Url) -ForegroundColor Red
    }
}
