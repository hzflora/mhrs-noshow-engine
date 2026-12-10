<#
.SYNOPSIS
    Taşınabilir paketi (mhrs-portable-bundle.zip) doğrulayarak hedef bilgisayara içe aktarır.
.DESCRIPTION
    1. ZIP içeriğini ve manifest.json içindeki tüm SHA-256 özetlerini doğrular.
    2. Eksik veya bozuk dosya varsa hiçbir hedef dosyaya dokunmadan durur.
    3. Mevcut dosyaları silmeden önce zaman damgalı yedek oluşturur.
    4. Modül 3 model/DB ve Modül 2 kalıcı artifact'lerini yerlerine yerleştirir.
    5. Pakette bulunan izinli Docker image tar dosyalarını `docker load` ile yükler.
    6. Modül 2 kardeş checkout'unun sabit commit'te bulunduğunu kontrol eder.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BundleZip,
    [string]$Module2Dir = "",
    [switch]$SkipDockerLoad
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $Root

if (-not (Test-Path -LiteralPath $BundleZip)) {
    throw "Paket dosyası bulunamadı: $BundleZip"
}

function Get-FileSha256([string]$Path) {
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToUpperInvariant()
}

function Copy-WithBackup([string]$Source, [string]$Destination, [string]$BackupRoot) {
    New-Item -ItemType Directory -Path (Split-Path -Parent $Destination) -Force | Out-Null
    if (Test-Path -LiteralPath $Destination) {
        $rel = $Destination.Substring($Root.Length + 1)
        $bak = Join-Path $BackupRoot $rel
        New-Item -ItemType Directory -Path (Split-Path -Parent $bak) -Force | Out-Null
        Copy-Item -LiteralPath $Destination -Destination $bak -Force
    }
    Copy-Item -LiteralPath $Source -Destination $Destination -Force
}

$stage = Join-Path $Root ("tmp\portable-import-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Path $stage -Force | Out-Null

try {
    Write-Host "[1/5] Paket açılıyor ve SHA-256 manifest doğrulanıyor..." -ForegroundColor Cyan
    Expand-Archive -LiteralPath $BundleZip -DestinationPath $stage -Force

    $manifestPath = Join-Path $stage "manifest.json"
    if (-not (Test-Path -LiteralPath $manifestPath)) {
        throw "Paket içinde manifest.json bulunamadı. İçe aktarma durduruldu."
    }
    $manifest = Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json

    foreach ($prop in $manifest.files_sha256.PSObject.Properties) {
        $rel = $prop.Name
        $expected = ([string]$prop.Value).ToUpperInvariant()
        $filePath = Join-Path $stage ($rel -replace '/', '\')
        if (-not (Test-Path -LiteralPath $filePath)) {
            throw "Manifest'te bildirilen dosya pakette eksik: $rel"
        }
        $actual = Get-FileSha256 $filePath
        if ($actual -ne $expected) {
            throw "SHA-256 uyuşmazlığı ($rel)! Beklenen: $expected, Bulunan: $actual"
        }
    }
    Write-Host "      Tüm dosya SHA-256 özetleri doğrulandı." -ForegroundColor Green

    $backupDir = Join-Path $Root ("tmp\import-backup-" + (Get-Date).ToString("yyyyMMdd-HHmmss"))

    Write-Host "[2/5] Modül 3 model ve veritabanı yerleştiriliyor..." -ForegroundColor Cyan
    Copy-WithBackup (Join-Path $stage "artifacts\module3\models\noshow.joblib") (Join-Path $Root "models\noshow.joblib") $backupDir
    Copy-WithBackup (Join-Path $stage "artifacts\module3\data\mhrs.db") (Join-Path $Root "data\mhrs.db") $backupDir

    Write-Host "[3/5] Modül 2 kalıcı artifact'leri yerleştiriliyor..." -ForegroundColor Cyan
    $m2Stage = Join-Path $stage "artifacts\module2\cikti"
    if (Test-Path -LiteralPath $m2Stage) {
        $m2Target = Join-Path $Root "scripts\docker-data\module2\cikti"
        New-Item -ItemType Directory -Path $m2Target -Force | Out-Null
        Get-ChildItem -LiteralPath $m2Stage -File | ForEach-Object {
            Copy-WithBackup $_.FullName (Join-Path $m2Target $_.Name) $backupDir
        }
    }

    Write-Host "[4/5] Docker image'ları yükleniyor..." -ForegroundColor Cyan
    $imgDir = Join-Path $stage "images"
    if (-not $SkipDockerLoad -and (Test-Path -LiteralPath $imgDir)) {
        if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
            Write-Warning "Docker kurulu değil; image tar yüklemesi atlandı."
        } else {
            & docker info *> $null
            if ($LASTEXITCODE -ne 0) {
                Write-Warning "Docker Engine çalışmıyor; Docker Desktop açıldıktan sonra 'docker load' yapın."
            } else {
                Get-ChildItem -LiteralPath $imgDir -Filter "*.tar" -File | ForEach-Object {
                    Write-Host "      docker load -i $($_.Name)"
                    & docker load -i $_.FullName
                    if ($LASTEXITCODE -ne 0) {
                        throw "docker load başarısız: $($_.Name)"
                    }
                }
            }
        }
    }

    Write-Host "[5/5] Modül 2 sabit commit kontrolü yapılıyor..." -ForegroundColor Cyan
    $pinned = [string]$manifest.module2_commit
    $bsArgs = @("-ExecutionPolicy", "Bypass", "-File", (Join-Path $PSScriptRoot "bootstrap_module2.ps1"), "-PinnedCommit", $pinned, "-StageDockerFiles")
    if (-not [string]::IsNullOrWhiteSpace($Module2Dir)) {
        $bsArgs += @("-TargetDir", $Module2Dir)
    }
    & powershell @bsArgs
    if ($LASTEXITCODE -ne 0) {
        Write-Warning "Modül 2 doğrulaması tamamlanamadı; hedef dizini kontrol edin."
    }

    Write-Host "[Tamam] Taşınabilir paket doğrulandı ve içe aktarıldı." -ForegroundColor Green
    if (Test-Path -LiteralPath $backupDir) {
        Write-Host "        Önceki dosyaların yedeği: $backupDir" -ForegroundColor Yellow
    }
} finally {
    if (Test-Path -LiteralPath $stage) {
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
}
