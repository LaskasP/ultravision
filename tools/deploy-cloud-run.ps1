[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidatePattern('^[a-z][a-z0-9-]{4,28}[a-z0-9]$')]
    [string] $ProjectId,

    [ValidateLength(1, 49)]
    [ValidatePattern('^[a-z][a-z0-9-]*[a-z0-9]$')]
    [string] $ServiceName = 'ultravision',

    [ValidatePattern('^[a-z]+-[a-z]+[0-9]+$')]
    [string] $Region = 'europe-west8',

    [ValidatePattern('^[a-z][a-z0-9-]{4,28}[a-z0-9]$')]
    [string] $ServiceAccountName = 'ultravision-runner',

    [ValidatePattern('^[A-Za-z0-9_-]+$')]
    [string] $SecretName = 'ultravision-api-token'
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$serviceAccountEmail = "$ServiceAccountName@$ProjectId.iam.gserviceaccount.com"

function Invoke-GCloud {
    param(
        [Parameter(Mandatory = $true)]
        [string[]] $Arguments
    )

    & gcloud @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "gcloud command failed with exit code $LASTEXITCODE."
    }
}

function Test-GCloudResource {
    param(
        [Parameter(Mandatory = $true)]
        [string[]] $Arguments
    )

    $null = & gcloud @Arguments 2>$null
    return $LASTEXITCODE -eq 0
}

function Get-ApiToken {
    if (-not [string]::IsNullOrWhiteSpace($env:ULTRAVISION_API_TOKEN)) {
        Write-Host 'Using ULTRAVISION_API_TOKEN from the current environment.'
        return $env:ULTRAVISION_API_TOKEN.Trim()
    }

    $envPath = Join-Path $repoRoot '.env'
    if (-not (Test-Path -LiteralPath $envPath)) {
        throw 'Set ULTRAVISION_API_TOKEN or create .env from .env.example before deploying.'
    }

    $tokenLine = Get-Content -LiteralPath $envPath |
        Where-Object { $_ -match '^\s*ULTRAVISION_API_TOKEN\s*=' } |
        Select-Object -Last 1

    if ($null -eq $tokenLine) {
        throw 'ULTRAVISION_API_TOKEN is missing from .env.'
    }

    $token = ($tokenLine -split '=', 2)[1].Trim()
    if (
        $token.Length -ge 2 -and
        (($token[0] -eq '"' -and $token[-1] -eq '"') -or
         ($token[0] -eq "'" -and $token[-1] -eq "'"))
    ) {
        $token = $token.Substring(1, $token.Length - 2)
    }

    Write-Host 'Using ULTRAVISION_API_TOKEN from .env.'
    return $token
}

function Get-TokenFingerprint {
    param(
        [Parameter(Mandatory = $true)]
        [string] $Token
    )

    $sha256 = [System.Security.Cryptography.SHA256]::Create()
    try {
        $bytes = [System.Text.Encoding]::UTF8.GetBytes($Token)
        $hash = $sha256.ComputeHash($bytes)
        $hex = -join ($hash | ForEach-Object { $_.ToString('x2') })
        return $hex.Substring(0, 32)
    }
    finally {
        $sha256.Dispose()
    }
}

if ($null -eq (Get-Command gcloud -ErrorAction SilentlyContinue)) {
    throw 'Google Cloud CLI was not found. Install it from https://cloud.google.com/sdk/docs/install and run gcloud auth login.'
}

$activeAccount = (& gcloud auth list --filter=status:ACTIVE --format='value(account)' | Select-Object -First 1)
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($activeAccount)) {
    throw 'No active Google Cloud account was found. Run gcloud auth login first.'
}

$apiToken = Get-ApiToken
if ($apiToken.Length -lt 32 -or $apiToken -eq 'replace-with-at-least-32-random-characters') {
    throw 'ULTRAVISION_API_TOKEN must be a non-placeholder value containing at least 32 characters.'
}
$tokenFingerprint = Get-TokenFingerprint -Token $apiToken

Write-Host "Deploying as $activeAccount to project $ProjectId in $Region."
$resolvedProjectId = (& gcloud projects describe $ProjectId `
    "--project=$ProjectId" `
    '--format=value(projectId)')
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($resolvedProjectId)) {
    throw "Google Cloud project $ProjectId was not found or is not accessible."
}

Write-Host 'Enabling required Google Cloud APIs...'
Invoke-GCloud -Arguments @(
    'services', 'enable',
    'run.googleapis.com',
    'cloudbuild.googleapis.com',
    'artifactregistry.googleapis.com',
    'secretmanager.googleapis.com',
    'iam.googleapis.com',
    "--project=$ProjectId",
    '--quiet'
)

$buildServiceAccountResource = $null
for ($attempt = 1; $attempt -le 6; $attempt++) {
    $buildServiceAccountResource = (& gcloud builds get-default-service-account `
        "--project=$ProjectId" `
        "--region=$Region" `
        '--format=value(serviceAccountEmail)' 2>$null)
    if (
        $LASTEXITCODE -eq 0 -and
        -not [string]::IsNullOrWhiteSpace($buildServiceAccountResource)
    ) {
        break
    }

    if ($attempt -lt 6) {
        Start-Sleep -Seconds 5
    }
}

if ([string]::IsNullOrWhiteSpace($buildServiceAccountResource)) {
    throw 'Cloud Build did not provide its default service account after the APIs were enabled.'
}
$buildServiceAccountEmail = ($buildServiceAccountResource.Trim() -split '/')[-1]

Write-Host "Granting Cloud Run Builder to $buildServiceAccountEmail..."
Invoke-GCloud -Arguments @(
    'projects', 'add-iam-policy-binding', $ProjectId,
    "--member=serviceAccount:$buildServiceAccountEmail",
    '--role=roles/run.builder',
    '--condition=None',
    '--quiet'
)

$serviceAccountExists = Test-GCloudResource -Arguments @(
    'iam', 'service-accounts', 'describe', $serviceAccountEmail,
    "--project=$ProjectId"
)
if (-not $serviceAccountExists) {
    Write-Host "Creating runtime service account $serviceAccountEmail..."
    Invoke-GCloud -Arguments @(
        'iam', 'service-accounts', 'create', $ServiceAccountName,
        '--display-name=Ultravision Cloud Run runtime',
        "--project=$ProjectId",
        '--quiet'
    )
}

$secretExists = Test-GCloudResource -Arguments @(
    'secrets', 'describe', $SecretName,
    "--project=$ProjectId"
)
if (-not $secretExists) {
    Write-Host "Creating Secret Manager secret $SecretName..."
    Invoke-GCloud -Arguments @(
        'secrets', 'create', $SecretName,
        '--replication-policy=automatic',
        '--labels=managed-by=ultravision-deploy',
        "--project=$ProjectId",
        '--quiet'
    )
}

$deployedFingerprint = (& gcloud secrets describe $SecretName `
    "--project=$ProjectId" `
    '--format=value(labels.token_fingerprint)' 2>$null)
if ($LASTEXITCODE -ne 0) {
    throw "Unable to inspect Secret Manager secret $SecretName."
}

if ($deployedFingerprint -ne $tokenFingerprint) {
    Write-Host "Adding a new version to $SecretName..."
    $tokenPath = [System.IO.Path]::GetTempFileName()
    try {
        $utf8WithoutBom = New-Object System.Text.UTF8Encoding($false)
        [System.IO.File]::WriteAllText($tokenPath, $apiToken, $utf8WithoutBom)
        Invoke-GCloud -Arguments @(
            'secrets', 'versions', 'add', $SecretName,
            "--data-file=$tokenPath",
            "--project=$ProjectId",
            '--quiet'
        )
    }
    finally {
        if (Test-Path -LiteralPath $tokenPath) {
            Remove-Item -LiteralPath $tokenPath -Force
        }
    }

    Invoke-GCloud -Arguments @(
        'secrets', 'update', $SecretName,
        "--update-labels=token_fingerprint=$tokenFingerprint",
        "--project=$ProjectId",
        '--quiet'
    )
}
else {
    Write-Host 'The deployed secret already matches the local API token.'
}

Write-Host 'Granting the runtime access to the API token...'
Invoke-GCloud -Arguments @(
    'secrets', 'add-iam-policy-binding', $SecretName,
    "--member=serviceAccount:$serviceAccountEmail",
    '--role=roles/secretmanager.secretAccessor',
    "--project=$ProjectId",
    '--quiet'
)

Write-Host 'Building the Dockerfile and deploying Cloud Run...'
Invoke-GCloud -Arguments @(
    'run', 'deploy', $ServiceName,
    "--source=$repoRoot",
    "--project=$ProjectId",
    "--region=$Region",
    '--platform=managed',
    '--allow-unauthenticated',
    '--port=8000',
    "--service-account=$serviceAccountEmail",
    "--set-secrets=ULTRAVISION_API_TOKEN=${SecretName}:latest",
    '--cpu=1',
    '--memory=1Gi',
    '--concurrency=1',
    '--min=0',
    '--max=1',
    '--timeout=60s',
    '--cpu-boost',
    '--execution-environment=gen2',
    '--quiet'
)

$serviceUrl = (& gcloud run services describe $ServiceName `
    "--project=$ProjectId" `
    "--region=$Region" `
    '--format=value(status.url)')
if ($LASTEXITCODE -ne 0 -or [string]::IsNullOrWhiteSpace($serviceUrl)) {
    throw 'The deployment completed, but its Cloud Run URL could not be determined.'
}
$serviceUrl = $serviceUrl.Trim()

$healthy = $false
for ($attempt = 1; $attempt -le 3; $attempt++) {
    try {
        $health = Invoke-RestMethod -Uri "$serviceUrl/healthz" -TimeoutSec 30
        if ($health.status -eq 'ok') {
            $healthy = $true
            break
        }
    }
    catch {
        if ($attempt -lt 3) {
            Start-Sleep -Seconds 5
        }
    }
}

if (-not $healthy) {
    Write-Warning "Deployment succeeded, but $serviceUrl/healthz did not become healthy during verification."
}

Write-Host ''
Write-Host 'Cloud Run deployment complete.' -ForegroundColor Green
Write-Host "Health: $serviceUrl/healthz"
Write-Host "Status: $serviceUrl/v1/status"
Write-Host 'The status endpoint still requires the configured Bearer token.'
