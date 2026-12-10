<#
.SYNOPSIS
    Masaüstü ve laptop arasında tek depo taşınabilirlik paketi (ZIP) oluşturur.
.DESCRIPTION
    İçerik:
    - source/mhrs-noshow-engine-source.zip (Modül 3 + integrations/module2/ dahil; .git, .venv, data, models, secrets hariç)
    - artifacts/module3/* (yerel data/mhrs.db ve models/noshow.joblib varsa isteğe bağlı kopya)
    - images/*.tar (Docker açıksa mhrs-module3-noshow:local ve mhrs-module2-triyaj:local)
    - manifest.json (tüm SHA-256 özetleri, commit'ler, image ID'leri, config hash'leri)
#>
[CmdletBinding()]
param(
    [string]$OutputZip = "dist\mhrs-portable-bundle.zip",
    [switch]$SkipDockerImages
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root

function Get-FileSha256([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToUpperInvariant()
}

$m2Dir = Join-Path $Root "integrations\module2"
foreach ($req in @("Dockerfile", "init_module2.py", "triyaj\api.py", "UPSTREAM.md")) {
    $full = Join-Path $m2Dir $req
    if (-not (Test-Path -LiteralPath $full)) {
        throw "Dahil edilmiş Modül 2 dosyası eksik: integrations\module2\$req"
    }
}

$outFull = if ([System.IO.Path]::IsPathRooted($OutputZip)) { $OutputZip } else { Join-Path $Root $OutputZip }
New-Item -ItemType Directory -Path (Split-Path -Parent $outFull) -Force | Out-Null

$stage = Join-Path $Root ("tmp\portable-export-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Path $stage -Force | Out-Null

try {
    $filesManifest = [ordered]@{}

    # 1) İsteğe bağlı yerel Modül 3 artefaktları (temiz klonda yoksa atlanır; Docker init otomatik üretir)
    $m3Model = Join-Path $Root "models\noshow.joblib"
    $m3Db = Join-Path $Root "data\mhrs.db"
    $m3ModelHash = $null
    $m3DbHash = $null
    if (Test-Path -LiteralPath $m3Model) {
        $dst = Join-Path $stage "artifacts\module3\models\noshow.joblib"
        New-Item -ItemType Directory -Path (Split-Path -Parent $dst) -Force | Out-Null
        Copy-Item -LiteralPath $m3Model -Destination $dst
        $m3ModelHash = Get-FileSha256 $dst
        $filesManifest["artifacts/module3/models/noshow.joblib"] = $m3ModelHash
    }
    if (Test-Path -LiteralPath $m3Db) {
        $dst = Join-Path $stage "artifacts\module3\data\mhrs.db"
        New-Item -ItemType Directory -Path (Split-Path -Parent $dst) -Force | Out-Null
        Copy-Item -LiteralPath $m3Db -Destination $dst
        $m3DbHash = Get-FileSha256 $dst
        $filesManifest["artifacts/module3/data/mhrs.db"] = $m3DbHash
    }

    # 2) Tek depo temiz source snapshot ZIP (integrations/module2/ dahil; .git, .venv, data, models, secrets hariç)
    $srcStage = Join-Path $stage "_src_tmp"
    $srcZipDir = Join-Path $stage "source"
    New-Item -ItemType Directory -Path $srcStage -Force | Out-Null
    New-Item -ItemType Directory -Path $srcZipDir -Force | Out-Null

    $excludeDirs = @(".git", ".venv", "venv", "__pycache__", ".pytest_cache", ".ruff_cache", "build", "dist", "tmp", "external", "data", "models", ".idea", ".vscode", ".codex", ".agents", "htmlcov")
    $allItems = Get-ChildItem -LiteralPath $Root -Recurse -Force -File
    foreach ($file in $allItems) {
        $rel = $file.FullName.Substring($Root.Length + 1)
        $parts = $rel -split '[\\/]'
        $skip = $false
        foreach ($p in $parts) {
            if ($excludeDirs -contains $p) { $skip = $true; break }
        }
        if ($skip) { continue }
        if ($rel -like "scripts\docker-data\*") { continue }
        if ($file.Name -match '^\.env($|\.)' -and $file.Name -ne ".env.example") { continue }
        if ($file.Extension -in @(".pem", ".key", ".p12", ".pfx", ".pyc", ".pyo", ".db", ".joblib")) { continue }

        $dest = Join-Path $srcStage $rel
        New-Item -ItemType Directory -Path (Split-Path -Parent $dest) -Force | Out-Null
        Copy-Item -LiteralPath $file.FullName -Destination $dest
    }

    if (-not (Test-Path -LiteralPath (Join-Path $srcStage "integrations\module2\triyaj\api.py"))) {
        throw "Source snapshot içine integrations/module2/triyaj/api.py eklenemedi."
    }

    $sourceZip = Join-Path $srcZipDir "mhrs-noshow-engine-source.zip"
    Compress-Archive -Path (Join-Path $srcStage "*") -DestinationPath $sourceZip -Force
    Remove-Item -LiteralPath $srcStage -Recurse -Force
    $sourceZipHash = Get-FileSha256 $sourceZip
    $filesManifest["source/mhrs-noshow-engine-source.zip"] = $sourceZipHash

    # 3) Docker image'ları (Modül 3 ve dahil edilmiş Modül 2)
    $dockerImages = [ordered]@{}
    $dockerRunning = $false
    if (-not $SkipDockerImages -and (Get-Command docker -ErrorAction SilentlyContinue)) {
        $prevPref = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        & docker info *> $null
        if ($LASTEXITCODE -eq 0) { $dockerRunning = $true }
        $ErrorActionPreference = $prevPref
    }

    if ($dockerRunning) {
        $imgDir = Join-Path $stage "images"
        foreach ($imgSpec in @(
            @{ Tag = "mhrs-module3-noshow:local"; File = "mhrs-module3-noshow.tar" },
            @{ Tag = "mhrs-module2-triyaj:local"; File = "mhrs-module2-triyaj.tar" }
        )) {
            $imgId = (& docker images -q $imgSpec.Tag).Trim()
            if ($imgId) {
                New-Item -ItemType Directory -Path $imgDir -Force | Out-Null
                $tarPath = Join-Path $imgDir $imgSpec.File
                & docker save -o $tarPath $imgSpec.Tag
                if ($LASTEXITCODE -ne 0) { throw "Docker image dışa aktarılamadı: $($imgSpec.Tag)" }
                $filesManifest["images/$($imgSpec.File)"] = Get-FileSha256 $tarPath
                $dockerImages[$imgSpec.Tag] = $imgId
            }
        }
    }

    # 4) Commit ve konfigürasyon özetleri
    $m3Commit = (& git -C $Root rev-parse HEAD 2>$null).Trim()
    $m2UpstreamCommit = "8d0241fd79eaa98ee9f5e7cfd4562ae4a8bda6a7"
    $upstreamText = Get-Content -LiteralPath (Join-Path $m2Dir "UPSTREAM.md") -Raw -Encoding UTF8
    if ($upstreamText -match '([0-9a-f]{40})') {
        $m2UpstreamCommit = $Matches[1]
    }

    $manifest = [ordered]@{
        bundle_schema_version = "2.0"
        single_repo_architecture = $true
        created_at_utc = (Get-Date).ToUniversalTime().ToString("o")
        target_platform = "linux/amd64"
        base_image = "python:3.12.10-slim-bookworm"
        module3_git_head = $m3Commit
        module3_source_snapshot_sha256 = $sourceZipHash
        module2_upstream_commit = $m2UpstreamCommit
        module2_vendored_path = "integrations/module2"
        docker_images = $dockerImages
        core_hashes = [ordered]@{
            module3_model_sha256 = $m3ModelHash
            module3_db_sha256 = $m3DbHash
            risk_config_sha256 = Get-FileSha256 (Join-Path $Root "config\risk.toml")
            scheduling_config_sha256 = Get-FileSha256 (Join-Path $Root "config\scheduling.toml")
        }
        files_sha256 = $filesManifest
    }

    $manifestPath = Join-Path $stage "manifest.json"
    $manifest | ConvertTo-Json -Depth 6 | Set-Content -LiteralPath $manifestPath -Encoding UTF8

    if (Test-Path -LiteralPath $outFull) {
        Remove-Item -LiteralPath $outFull -Force
    }
    Compress-Archive -Path (Join-Path $stage "*") -DestinationPath $outFull -Force
    $bundleHash = Get-FileSha256 $outFull
    Write-Host "[Tamam] Tek depo taşınabilir paketi oluşturuldu: $outFull" -ForegroundColor Green
    Write-Host "        Paket SHA-256: $bundleHash" -ForegroundColor Cyan
} finally {
    if (Test-Path -LiteralPath $stage) {
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
}
