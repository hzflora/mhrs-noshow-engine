<#
.SYNOPSIS
    MHRS Modül 2 (mhrs-ai-triyaj) deposunu sabit commit ile kardeş dizine hazırlar.
.DESCRIPTION
    - Hedef dizin yoksa depoyu klonlar ve sabit commit'e (detached HEAD) geçer.
    - Hedef dizin zaten varsa kirli çalışma ağacı veya farklı commit durumunda
      otomatik reset yapmaz; hata ile durur.
    - Modül 2 kaynak kodunu Modül 3 deposuna kopyalamaz.
    - Docker build için gereken şablon dosyaları mevcut kullanıcı dosyalarını
      ezmeden yerel olarak hazırlar ve Modül 2'nin .git/info/exclude dosyasına ekler.
#>
[CmdletBinding()]
param(
    [string]$RepoUrl = "https://github.com/beytullaherden1/mhrs-ai-triyaj.git",
    [string]$PinnedCommit = "8d0241fd79eaa98ee9f5e7cfd4562ae4a8bda6a7",
    [string]$TargetDir = "",
    [switch]$StageDockerFiles
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Module3Root = Split-Path -Parent $PSScriptRoot
if ([string]::IsNullOrWhiteSpace($TargetDir)) {
    $ParentRoot = Split-Path -Parent $Module3Root
    $TargetDir = Join-Path $ParentRoot "mhrs-ai-triyaj"
}

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    throw "git komutu bulunamadı. Lütfen Git kurulu olduğundan emin olun."
}

if (-not (Test-Path -LiteralPath $TargetDir)) {
    Write-Host "[Modül 2] Klonlanıyor: $RepoUrl -> $TargetDir" -ForegroundColor Cyan
    & git clone $RepoUrl $TargetDir
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "[Modül 2] Varsayılan SSL arka ucu başarısız; OpenSSL arka ucu ile tekrar deneniyor..."
        & git -c http.sslBackend=openssl clone $RepoUrl $TargetDir
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Modül 2 deposu klonlanamadı (çıkış kodu: $LASTEXITCODE)."
    }
    Write-Host "[Modül 2] Sabit commit checkout yapılıyor: $PinnedCommit" -ForegroundColor Cyan
    & git -C $TargetDir checkout --detach $PinnedCommit
    if ($LASTEXITCODE -ne 0) {
        throw "Modül 2 sabit commit ($PinnedCommit) checkout başarısız."
    }
} else {
    if (-not (Test-Path -LiteralPath (Join-Path $TargetDir ".git"))) {
        throw "Hedef dizin ($TargetDir) zaten var ancak geçerli bir Git deposu değil. İşlem durduruldu."
    }

    $statusLines = & git -C $TargetDir status --porcelain
    if ($LASTEXITCODE -ne 0) {
        throw "Modül 2 git status denetimi başarısız."
    }
    if ($statusLines) {
        Write-Error "Modül 2 deposunda ($TargetDir) commit edilmemiş yerel değişiklikler bulundu. Otomatik reset yapılmaz!"
        $statusLines | ForEach-Object { Write-Host "  $_" -ForegroundColor Yellow }
        exit 1
    }

    $currentHead = (& git -C $TargetDir rev-parse HEAD).Trim()
    if ($LASTEXITCODE -ne 0) {
        throw "Modül 2 HEAD commit okunamadı."
    }
    if ($currentHead -ne $PinnedCommit) {
        throw "Modül 2 commit uyuşmazlığı! Beklenen: $PinnedCommit, Mevcut: $currentHead. Otomatik reset yapılmaz."
    }
    Write-Host "[Modül 2] Doğrulandı: $TargetDir @ $currentHead (temiz)" -ForegroundColor Green
}

$licenseCandidates = @("LICENSE", "LICENSE.md", "LICENSE.txt", "COPYING")
$hasLicense = $false
foreach ($cand in $licenseCandidates) {
    if (Test-Path -LiteralPath (Join-Path $TargetDir $cand)) {
        $hasLicense = $true
        break
    }
}
if (-not $hasLicense) {
    Write-Warning "[Modül 2] Depo kökünde açık bir LICENSE dosyası bulunamadı. Kaynak kod Modül 3 deposuna kopyalanmaz ve kamuya yayımlanmaz; yalnızca yerel build için kullanılır."
}

if ($StageDockerFiles) {
    $templateDir = Join-Path $Module3Root "docker\module2"
    $excludeFile = Join-Path $TargetDir ".git\info\exclude"
    $stagedNames = @(
        @{ Src = "Dockerfile"; Dst = "Dockerfile.mhrs-compose" },
        @{ Src = "requirements.lock"; Dst = "requirements.mhrs-compose.lock" },
        @{ Src = "init_module2.py"; Dst = "init_module2.mhrs-compose.py" },
        @{ Src = ".dockerignore"; Dst = ".dockerignore.mhrs-compose" }
    )

    $existingExcludes = @()
    if (Test-Path -LiteralPath $excludeFile) {
        $existingExcludes = Get-Content -LiteralPath $excludeFile -ErrorAction SilentlyContinue
    }

    foreach ($item in $stagedNames) {
        $srcPath = Join-Path $templateDir $item.Src
        if (-not (Test-Path -LiteralPath $srcPath)) {
            continue
        }
        $dstPath = Join-Path $TargetDir $item.Dst
        if (Test-Path -LiteralPath $dstPath) {
            $srcHash = (Get-FileHash -LiteralPath $srcPath -Algorithm SHA256).Hash
            $dstHash = (Get-FileHash -LiteralPath $dstPath -Algorithm SHA256).Hash
            if ($srcHash -ne $dstHash) {
                Copy-Item -LiteralPath $srcPath -Destination $dstPath -Force
            }
        } else {
            Copy-Item -LiteralPath $srcPath -Destination $dstPath
        }
        if ($existingExcludes -notcontains $item.Dst) {
            Add-Content -LiteralPath $excludeFile -Value $item.Dst -Encoding UTF8
            $existingExcludes += $item.Dst
        }
    }
    Write-Host "[Modül 2] Docker yardımcı dosyaları yerel olarak hazırlandı ve .git/info/exclude içine eklendi." -ForegroundColor Green
}

Write-Host "[Modül 2] Hazır: $TargetDir (commit: $PinnedCommit)" -ForegroundColor Green
