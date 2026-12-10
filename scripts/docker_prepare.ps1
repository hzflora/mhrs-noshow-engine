<#
.SYNOPSIS
    MHRS Modül 2 + Modül 3 tek depo Docker Compose ortamını doğrular ve image'ları derler.
    Harici kardeş klasör veya önceden hazırlanmış data/models gerektirmez.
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
    "compose.yaml",
    "Dockerfile",
    "config\risk.toml",
    "config\scheduling.toml",
    "docker\module3\init_module3.py",
    "integrations\module2\Dockerfile",
    "integrations\module2\init_module2.py",
    "integrations\module2\triyaj\api.py"
)
foreach ($rel in $requiredFiles) {
    $full = Join-Path $Root $rel
    if (-not (Test-Path -LiteralPath $full)) {
        throw "Gerekli dosya eksik: $rel"
    }
}

Write-Host "[1/2] compose.yaml doğrulanıyor (tek depo, harici bağımlılık yok)..." -ForegroundColor Cyan
& docker compose config --quiet
if ($LASTEXITCODE -ne 0) {
    throw "compose.yaml doğrulaması başarısız."
}

if (-not $SkipBuild) {
    Write-Host "[2/2] Docker image'ları derleniyor (linux/amd64)..." -ForegroundColor Cyan
    & docker compose build
    if ($LASTEXITCODE -ne 0) {
        throw "docker compose build başarısız oldu."
    }
} else {
    Write-Host "[2/2] -SkipBuild nedeniyle build atlandı." -ForegroundColor Yellow
}
