<#
.SYNOPSIS
    İki bilgisayar (masaüstü / laptop) arasında aynılık doğrulaması yapar.
.DESCRIPTION
    Modül 3 & Modül 2 commit, Docker image ID'leri, Python/bağımlılık sürümleri,
    model ve SQLite SHA-256 değerleri, SQLite integrity_check/user_version=102
    ve canlı API sağlık uç noktalarını kontrol edip tablo + JSON rapor üretir.
#>
[CmdletBinding()]
param(
    [string]$Module2Dir = "",
    [string]$OutputJson = "reports\docker_verify_report.json"
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root

if ([string]::IsNullOrWhiteSpace($Module2Dir)) {
    $Module2Dir = Join-Path (Split-Path -Parent $Root) "mhrs-ai-triyaj"
}

function Get-OptionalSha256([string]$Path) {
    if (Test-Path -LiteralPath $Path) {
        return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToUpperInvariant()
    }
    return $null
}

$m3Commit = (& git -C $Root rev-parse HEAD 2>$null).Trim()
$m2Commit = $null
if (Test-Path -LiteralPath (Join-Path $Module2Dir ".git")) {
    $m2Commit = (& git -C $Module2Dir rev-parse HEAD 2>$null).Trim()
}

$m3ModelHash = Get-OptionalSha256 (Join-Path $Root "models\noshow.joblib")
$m3DbHash = Get-OptionalSha256 (Join-Path $Root "data\mhrs.db")
$m2ModelHash = Get-OptionalSha256 (Join-Path $Root "scripts\docker-data\module2\cikti\triyaj_model.joblib")
$m2DbHash = Get-OptionalSha256 (Join-Path $Root "scripts\docker-data\module2\cikti\mhrs.db")

$pyExe = Join-Path $Root ".venv\Scripts\python.exe"
$sqliteCheck = $null
if ((Test-Path -LiteralPath $pyExe) -and (Test-Path -LiteralPath (Join-Path $Root "data\mhrs.db"))) {
    $rawSql = & $pyExe -c "import json, sqlite3; c=sqlite3.connect('file:data/mhrs.db?mode=ro', uri=True); print(json.dumps({'integrity': c.execute('PRAGMA integrity_check').fetchone()[0], 'user_version': c.execute('PRAGMA user_version').fetchone()[0]})); c.close()"
    if ($LASTEXITCODE -eq 0) {
        $sqliteCheck = $rawSql | ConvertFrom-Json
    }
}

$dockerRunning = $false
$m3ImageId = $null
$m2ImageId = $null
$m3ContainerPy = $null
$m2ContainerPy = $null
if (Get-Command docker -ErrorAction SilentlyContinue) {
    $prevPref = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & docker info *> $null
    $dockerExit = $LASTEXITCODE
    $ErrorActionPreference = $prevPref
    if ($dockerExit -eq 0) {
        $dockerRunning = $true
        $m3ImageId = (& docker images -q mhrs-module3-noshow:local).Trim()
        $m2ImageId = (& docker images -q mhrs-module2-triyaj:local).Trim()
        $m3ContainerPy = (& docker compose exec -T mhrs-module3-api python -c "import platform, sklearn; print(f'{platform.python_version()} | sklearn={sklearn.__version__}')" 2>$null)
        $m2ContainerPy = (& docker compose exec -T mhrs-module2-api python -c "import platform, sklearn; print(f'{platform.python_version()} | sklearn={sklearn.__version__}')" 2>$null)
    }
}

function Probe-Url([string]$Url) {
    try {
        $r = Invoke-WebRequest -Uri $Url -TimeoutSec 5 -UseBasicParsing
        return [ordered]@{ reachable = $true; status_code = [int]$r.StatusCode }
    } catch {
        return [ordered]@{ reachable = $false; status_code = $null }
    }
}

$report = [ordered]@{
    verified_at_utc = (Get-Date).ToUniversalTime().ToString("o")
    computer_name = $env:COMPUTERNAME
    docker_engine_running = $dockerRunning
    module3_git_head = $m3Commit
    module2_git_head = $m2Commit
    docker_images = [ordered]@{
        module3 = if ($m3ImageId) { $m3ImageId } else { $null }
        module2 = if ($m2ImageId) { $m2ImageId } else { $null }
    }
    container_runtimes = [ordered]@{
        module3 = if ($m3ContainerPy) { ($m3ContainerPy | Out-String).Trim() } else { $null }
        module2 = if ($m2ContainerPy) { ($m2ContainerPy | Out-String).Trim() } else { $null }
    }
    hashes = [ordered]@{
        module3_model_sha256 = $m3ModelHash
        module3_db_sha256 = $m3DbHash
        module2_model_sha256 = $m2ModelHash
        module2_db_sha256 = $m2DbHash
        db_copy_matches_source = ($null -ne $m3DbHash -and $m3DbHash -eq $m2DbHash)
    }
    sqlite = $sqliteCheck
    endpoints = [ordered]@{
        module2_web_ui = Probe-Url "http://127.0.0.1:8501/"
        module3_streamlit = Probe-Url "http://127.0.0.1:8502/_stcore/health"
        module3_health = Probe-Url "http://127.0.0.1:8000/health"
        module2_saglik = Probe-Url "http://127.0.0.1:8001/saglik"
    }
}

$outFull = if ([System.IO.Path]::IsPathRooted($OutputJson)) { $OutputJson } else { Join-Path $Root $OutputJson }
New-Item -ItemType Directory -Path (Split-Path -Parent $outFull) -Force | Out-Null
$report | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $outFull -Encoding UTF8

$rows = @(
    [pscustomobject]@{ Kontrol = "Docker Engine"; Deger = $dockerRunning }
    [pscustomobject]@{ Kontrol = "Modül 3 Commit"; Deger = $m3Commit }
    [pscustomobject]@{ Kontrol = "Modül 2 Commit"; Deger = $m2Commit }
    [pscustomobject]@{ Kontrol = "Modül 3 Image ID"; Deger = $report.docker_images.module3 }
    [pscustomobject]@{ Kontrol = "Modül 2 Image ID"; Deger = $report.docker_images.module2 }
    [pscustomobject]@{ Kontrol = "Modül 3 Model SHA-256"; Deger = $m3ModelHash }
    [pscustomobject]@{ Kontrol = "Modül 3 DB SHA-256"; Deger = $m3DbHash }
    [pscustomobject]@{ Kontrol = "Modül 2 Model SHA-256"; Deger = $m2ModelHash }
    [pscustomobject]@{ Kontrol = "Modül 2 DB = Kaynak DB"; Deger = $report.hashes.db_copy_matches_source }
    [pscustomobject]@{ Kontrol = "SQLite integrity / user_version"; Deger = if ($sqliteCheck) { "$($sqliteCheck.integrity) / $($sqliteCheck.user_version)" } else { "-" } }
    [pscustomobject]@{ Kontrol = "HTTP Modül 2 Ana UI (8501)"; Deger = $report.endpoints.module2_web_ui.status_code }
    [pscustomobject]@{ Kontrol = "HTTP Modül 3 Streamlit (8502)"; Deger = $report.endpoints.module3_streamlit.status_code }
    [pscustomobject]@{ Kontrol = "HTTP /health (8000)"; Deger = $report.endpoints.module3_health.status_code }
    [pscustomobject]@{ Kontrol = "HTTP /saglik (8001)"; Deger = $report.endpoints.module2_saglik.status_code }
)
$rows | Format-Table -AutoSize
Write-Host "JSON doğrulama raporu yazıldı: $outFull" -ForegroundColor Green
