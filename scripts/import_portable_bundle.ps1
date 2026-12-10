<#
.SYNOPSIS
    Tek depo taşınabilir paketini (mhrs-portable-bundle.zip) doğrulayarak hedef bilgisayara içe aktarır.
.DESCRIPTION
    1. ZIP içeriğini ve manifest.json içindeki tüm SHA-256 özetlerini doğrular.
    2. Eksik veya bozuk dosya varsa hiçbir hedef dosyaya dokunmadan durur.
    3. Mevcut dosyaları silmeden önce zaman damgalı yedek oluşturur.
    4. Pakette bulunan isteğe bağlı Modül 3 artefaktlarını yerleştirir.
    5. Pakette bulunan Docker image tar dosyalarını `docker load` ile yükler.
    6. Dahil edilmiş `integrations/module2/` kaynak yapısını doğrular (harici depo klonlamaz).
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [string]$BundleZip,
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
    Write-Host "[1/4] Paket açılıyor ve SHA-256 manifest doğrulanıyor..." -ForegroundColor Cyan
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

    Write-Host "[2/4] İsteğe bağlı yerel Modül 3 artefaktları yerleştiriliyor..." -ForegroundColor Cyan
    $m3ModelSrc = Join-Path $stage "artifacts\module3\models\noshow.joblib"
    $m3DbSrc = Join-Path $stage "artifacts\module3\data\mhrs.db"
    if (Test-Path -LiteralPath $m3ModelSrc) {
        Copy-WithBackup $m3ModelSrc (Join-Path $Root "models\noshow.joblib") $backupDir
    }
    if (Test-Path -LiteralPath $m3DbSrc) {
        Copy-WithBackup $m3DbSrc (Join-Path $Root "data\mhrs.db") $backupDir
    }

    Write-Host "[3/4] Docker image'ları yükleniyor..." -ForegroundColor Cyan
    $imgDir = Join-Path $stage "images"
    if (-not $SkipDockerLoad -and (Test-Path -LiteralPath $imgDir)) {
        if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
            Write-Warning "Docker kurulu değil; image tar yüklemesi atlandı."
        } else {
            $prevPref = $ErrorActionPreference
            $ErrorActionPreference = "Continue"
            & docker info *> $null
            $dockerExit = $LASTEXITCODE
            $ErrorActionPreference = $prevPref
            if ($dockerExit -ne 0) {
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

    Write-Host "[4/4] Dahil edilmiş integrations/module2/ kaynak yapısı doğrulanıyor..." -ForegroundColor Cyan
    foreach ($req in @("Dockerfile", "init_module2.py", "triyaj\api.py", "UPSTREAM.md")) {
        $p = Join-Path $Root "integrations\module2\$req"
        if (-not (Test-Path -LiteralPath $p)) {
            throw "Dahil edilmiş Modül 2 dosyası eksik: integrations\module2\$req"
        }
    }

    Write-Host "[Tamam] Taşınabilir paket doğrulandı ve içe aktarıldı. Başlatmak için: docker compose up -d --build" -ForegroundColor Green
    if (Test-Path -LiteralPath $backupDir) {
        Write-Host "        Önceki dosyaların yedeği: $backupDir" -ForegroundColor Yellow
    }
} finally {
    if (Test-Path -LiteralPath $stage) {
        Remove-Item -LiteralPath $stage -Recurse -Force
    }
}
