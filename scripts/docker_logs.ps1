<#
.SYNOPSIS
    MHRS Docker Compose servis loglarını görüntüler.
#>
[CmdletBinding()]
param(
    [string]$Service = "",
    [int]$Tail = 100,
    [switch]$Follow
)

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

$argsList = @("compose", "logs", "--tail", "$Tail")
if ($Follow) {
    $argsList += "-f"
}
if (-not [string]::IsNullOrWhiteSpace($Service)) {
    $argsList += $Service
}

& docker @argsList
