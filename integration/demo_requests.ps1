param(
    [switch]$IncludeDemo
)
$ErrorActionPreference = 'Stop'
# Yalnız yerel sunum; base URL bilerek sabittir.
$base = 'http://127.0.0.1:8000'
$examples = Join-Path $PSScriptRoot 'examples'
$health = Invoke-RestMethod "$base/health"
$health | ConvertTo-Json -Depth 10
Invoke-RestMethod "$base/api/v1/model/info" | ConvertTo-Json -Depth 20
$calendar = Get-Content -LiteralPath (Join-Path $examples 'schedule.response.json') -Raw | ConvertFrom-Json
$risk = Get-Content -LiteralPath (Join-Path $examples 'risk-unknown.response.json') -Raw | ConvertFrom-Json
Invoke-RestMethod "$base/api/v1/doctors/$($calendar.doctor_id)/schedule?date=$($calendar.date)" | ConvertTo-Json -Depth 20
Invoke-RestMethod "$base/api/v1/appointments/$($risk.appointment_id)/risk" | ConvertTo-Json -Depth 20
foreach ($case in @(
    @{ File = 'recommendation.request.json'; Path = '/api/v1/scheduling/recommendations' },
    @{ File = 'simulation.request.json'; Path = '/api/v1/simulations/compare' }
)) {
    $body = Get-Content -LiteralPath (Join-Path $examples $case.File) -Raw -Encoding UTF8
    Invoke-RestMethod -Method Post -Uri ($base + $case.Path) -ContentType 'application/json; charset=utf-8' -Body ([System.Text.Encoding]::UTF8.GetBytes($body)) | ConvertTo-Json -Depth 30
}
if ($IncludeDemo) {
    Invoke-RestMethod "$base/api/v1/demo/e2e" | ConvertTo-Json -Depth 35
}
