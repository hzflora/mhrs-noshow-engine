<#
.SYNOPSIS
    Masaüstü ve laptop arasında birebir taşınabilirlik paketi (ZIP) oluşturur.
.DESCRIPTION
    İçerik:
    - artifacts/module3/models/noshow.joblib
    - artifacts/module3/data/mhrs.db
    - artifacts/module2/cikti/* (triyaj_model.joblib, mhrs.db, triyaj_rapor.json, module2_manifest.json)
    - source/mhrs-noshow-engine-source.zip (.git, .venv, data, models, external, secrets hariç)
    - images/mhrs-module3-noshow.tar (varsa; Modül 2 image'ı lisans izni olmadıkça dahil edilmez)
    - manifest.json (tüm SHA-256 özetleri, commit'ler, image ID'leri, config hash'leri)
#>
[CmdletBinding()]
param(
    [string]$OutputZip = "dist\mhrs-portable-bundle.zip",
    [string]$Module2Dir = "",
    [switch]$IncludeModule2Image,
    [switch]$SkipDockerImages
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root

if ([string]::IsNullOrWhiteSpace($Module2Dir)) {
    $Module2Dir = Join-Path (Split-Path -Parent $Root) "mhrs-ai-triyaj"
}

function Get-FileSha256([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToUpperInvariant()
}

$m3Model = Join-Path $Root "models\noshow.joblib"
$m3Db = Join-Path $Root "data\mhrs.db"
if (-not (Test-Path -LiteralPath $m3Model)) { throw "Modül 3 modeli bulunamadı: $m3Model" }
if (-not (Test-Path -LiteralPath $m3Db)) { throw "Modül 3 veritabanı bulunamadı: $m3Db" }

$outFull = if ([System.IO.Path]::IsPathRooted($OutputZip)) { $OutputZip } else { Join-Path $Root $OutputZip }
New-Item -ItemType Directory -Path (Split-Path -Parent $outFull) -Force | Out-Null

$stage = Join-Path $Root ("tmp\portable-export-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Path $stage -Force | Out-Null

try {
    $filesManifest = [ordered]@{}

    # 1) Modül 3 artifact'leri
    $m3ArtDir = Join-Path $stage "artifacts\module3"
    New-Item -ItemType Directory -Path (Join-Path $m3ArtDir "models") -Force | Out-Null
    New-Item -ItemType Directory -Path (Join-Path $m3ArtDir "data") -Force | Out-Null
    Copy-Item -LiteralPath $m3Model -Destination (Join-Path $m3ArtDir "models\noshow.joblib")
    Copy-Item -LiteralPath $m3Db -Destination (Join-Path $m3ArtDir "data\mhrs.db")
    $filesManifest["artifacts/module3/models/noshow.joblib"] = Get-FileSha256 (Join-Path $m3ArtDir "models\noshow.joblib")
    $filesManifest["artifacts/module3/data/mhrs.db"] = Get-FileSha256 (Join-Path $m3ArtDir "data\mhrs.db")

    # 2) Modül 2 kalıcı artifact'leri (varsa)
    $m2CiktiSrc = Join-Path $Root "scripts\docker-data\module2\cikti"
    $m2ArtDir = Join-Path $stage "artifacts\module2\cikti"
    $m2Expected = @("mhrs.db", "triyaj_model.joblib", "triyaj_rapor.json", "module2_manifest.json")
    $m2ModelHash = $null
    $m2DbHash = $null
    foreach ($name in $m2Expected) {
        $src = Join-Path $m2CiktiSrc $name
        if (Test-Path -LiteralPath $src) {
            New-Item -ItemType Directory -Path $m2ArtDir -Force | Out-Null
            $dst = Join-Path $m2ArtDir $name
            Copy-Item -LiteralPath $src -Destination $dst
            $h = Get-FileSha256 $dst
            $filesManifest["artifacts/module2/cikti/$name"] = $h
            if ($name -eq "triyaj_model.joblib") { $m2ModelHash = $h }
            if ($name -eq "mhrs.db") { $m2DbHash = $h }
        }
    }

    # 3) Modül 3 temiz source snapshot ZIP (secret, .git, .venv, data, models, external hariç)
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

    $sourceZip = Join-Path $srcZipDir "mhrs-noshow-engine-source.zip"
    Compress-Archive -Path (Join-Path $srcStage "*") -DestinationPath $sourceZip -Force
    Remove-Item -LiteralPath $srcStage -Recurse -Force
    $sourceZipHash = Get-FileSha256 $sourceZip
    $filesManifest["source/mhrs-noshow-engine-source.zip"] = $sourceZipHash

    # 4) Docker image'ları (Modül 3 her zaman izinli; Modül 2 yalnızca açık izin bayrağıyla)
    $dockerImages = [ordered]@{}
    $dockerRunning = $false
    if (-not $SkipDockerImages -and (Get-Command docker -ErrorAction SilentlyContinue)) {
        & docker info *> $null
        if ($LASTEXITCODE -eq 0) { $dockerRunning = $true }
    }

    if ($dockerRunning) {
        $imgDir = Join-Path $stage "images"
        $m3ImgId = (& docker images -q mhrs-module3-noshow:local).Trim()
        if ($m3ImgId) {
            New-Item -ItemType Directory -Path $imgDir -Force | Out-Null
            $m3Tar = Join-Path $imgDir "mhrs-module3-noshow.tar"
            & docker save -o $m3Tar mhrs-module3-noshow:local
            if ($LASTEXITCODE -ne 0) { throw "Modül 3 image dışa aktarılamadı." }
            $filesManifest["images/mhrs-module3-noshow.tar"] = Get-FileSha256 $m3Tar
            $dockerImages["mhrs-module3-noshow:local"] = $m3ImgId
        }
        if ($IncludeModule2Image) {
            $m2ImgId = (& docker images -q mhrs-module2-triyaj:local).Trim()
            if ($m2ImgId) {
                New-Item -ItemType Directory -Path $imgDir -Force | Out-Null
                $m2Tar = Join-Path $imgDir "mhrs-module2-triyaj.tar"
                & docker save -o $m2Tar mhrs-module2-triyaj:local
                if ($LASTEXITCODE -ne 0) { throw "Modül 2 image dışa aktarılamadı." }
                $filesManifest["images/mhrs-module2-triyaj.tar"] = Get-FileSha256 $m2Tar
                $dockerImages["mhrs-module2-triyaj:local"] = $m2ImgId
            }
        }
    }

    # 5) Commit ve konfigürasyon özetleri
    $m3Commit = (& git -C $Root rev-parse HEAD 2>$null).Trim()
    $m2Commit = "8d0241fd79eaa98ee9f5e7cfd4562ae4a8bda6a7"
    if (Test-Path -LiteralPath (Join-Path $Module2Dir ".git")) {
        $m2Commit = (& git -C $Module2Dir rev-parse HEAD 2>$null).Trim()
    }

    $manifest = [ordered]@{
        bundle_schema_version = "1.0"
        created_at_utc = (Get-Date).ToUniversalTime().ToString("o")
        target_platform = "linux/amd64"
        base_image = "python:3.12.10-slim-bookworm"
        module3_git_head = $m3Commit
        module3_source_snapshot_sha256 = $sourceZipHash
        module2_commit = $m2Commit
        module2_image_included = [bool]$IncludeModule2Image
        module2_license_note = "Modül 2 deposunda açık LICENSE dosyası olmadığından varsayılan pakette kaynak/image yayımlanmaz; hedef bilgisayarda bootstrap_module2.ps1 ile sabit commit'ten yerel build yapılır."
        docker_images = $dockerImages
        core_hashes = [ordered]@{
            module3_model_sha256 = $filesManifest["artifacts/module3/models/noshow.joblib"]
            module3_db_sha256 = $filesManifest["artifacts/module3/data/mhrs.db"]
            module2_model_sha256 = $m2ModelHash
            module2_db_sha256 = $m2DbHash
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
    Write-Host "[Tamam] Taşınabilir paket oluşturuldu: $outFull" -ForegroundColor Green
    Write-Host "        Paket SHA-256: $bundleHash" -ForegroundColor Cyan
} finally {
    if (Test-Path -LiteralPath $stage) {
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
}
