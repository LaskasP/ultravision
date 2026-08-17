[CmdletBinding()]
param(
    [ValidatePattern('^https://[^/]+(?:/.*)?$')]
    [string] $BaseUrl = 'https://ultravision-77725073497.europe-west8.run.app',

    [string] $ApiToken = $env:ULTRAVISION_API_TOKEN
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$normalizedBaseUrl = $BaseUrl.TrimEnd('/')

Write-Host "GET $normalizedBaseUrl/openapi.json"
$openApi = Invoke-RestMethod `
    -Uri "$normalizedBaseUrl/openapi.json" `
    -Method Get `
    -Headers @{ Accept = 'application/json' } `
    -TimeoutSec 30

if ($openApi.info.title -ne 'Ultravision') {
    throw "Unexpected API response: $($openApi.info | ConvertTo-Json -Compress)"
}

Write-Host "API response: title=$($openApi.info.title), version=$($openApi.info.version)"

if ([string]::IsNullOrWhiteSpace($ApiToken)) {
    Write-Host 'ULTRAVISION_API_TOKEN is not set; skipping authenticated GET /v1/status.'
    exit 0
}

Write-Host "GET $normalizedBaseUrl/v1/status"
$status = Invoke-RestMethod `
    -Uri "$normalizedBaseUrl/v1/status" `
    -Method Get `
    -Headers @{
        Accept = 'application/json'
        Authorization = "Bearer $($ApiToken.Trim())"
    } `
    -TimeoutSec 30

Write-Host 'Status response:'
$status | ConvertTo-Json -Depth 10
