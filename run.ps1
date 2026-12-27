<#
.SYNOPSIS
    One-command launcher for the Kinly full-stack platform (Windows PowerShell).
.DESCRIPTION
    Starts PostgreSQL, Redis, private MinIO, Caregiver Matching (XGBoost),
    Fee Recommendation (LightGBM CQR), FastAPI Backend (auto-migrating + auto-seeding
    15 showcase accounts), and the bilingual React/TanStack Start Frontend.
.EXAMPLE
    .\run.ps1
    .\run.ps1 -NoBuild
    .\run.ps1 -SeedDatasets
    .\run.ps1 -WithHandoff
    .\run.ps1 -Stop
    .\run.ps1 -Clean
#>

[CmdletBinding()]
param(
    [switch]$NoBuild,
    [switch]$WithHandoff,
    [switch]$SeedDatasets,
    [switch]$Stop,
    [switch]$Clean,
    [switch]$Logs
)

$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

function Read-DotEnvValue {
    param([string]$Key, [string]$Default)
    $envVal = [Environment]::GetEnvironmentVariable($Key)
    if (-not [string]::IsNullOrWhiteSpace($envVal)) { return $envVal }
    if (Test-Path ".env") {
        foreach ($line in Get-Content ".env") {
            if ($line -match "^\s*#") { continue }
            if ($line -match "^\s*$([regex]::Escape($Key))\s*=\s*(.*)\s*$") {
                $val = $Matches[1].Trim().Trim('"').Trim("'")
                if (-not [string]::IsNullOrWhiteSpace($val)) { return $val }
            }
        }
    }
    return $Default
}

# 1. Verify Docker is available and running
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Error "Docker is not installed or not on PATH. Install Docker Desktop first."
    exit 1
}
docker info *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Error "Docker daemon is not running. Start Docker Desktop and try again."
    exit 1
}

if ($Stop) {
    Write-Host "[kinly] Stopping Kinly services..." -ForegroundColor Cyan
    docker compose --profile handoff-llm down
    exit $LASTEXITCODE
}

if ($Clean) {
    Write-Host "[kinly] Stopping Kinly services and removing persistent volumes..." -ForegroundColor Yellow
    docker compose --profile handoff-llm down -v
    exit $LASTEXITCODE
}

if ($Logs) {
    docker compose --profile handoff-llm logs -f
    exit $LASTEXITCODE
}

# 2. Ensure .env exists
if (-not (Test-Path ".env")) {
    if (Test-Path ".env.example") {
        Copy-Item ".env.example" ".env"
        Write-Host "[kinly] Created .env from .env.example." -ForegroundColor Green
    } else {
        Write-Error ".env.example not found in $PSScriptRoot"
        exit 1
    }
}

$frontendPort = Read-DotEnvValue "FRONTEND_PORT" "3000"
$backendPort  = Read-DotEnvValue "BACKEND_PORT"  "8000"
$matchingPort = Read-DotEnvValue "MATCHING_PORT" "8001"
$handoffPort  = Read-DotEnvValue "HANDOFF_PORT"  "8002"
$feePort      = Read-DotEnvValue "FEE_PORT"      "8003"
$minioUiPort  = Read-DotEnvValue "MINIO_CONSOLE_PORT" "9001"

# 3. Build and start Compose stack
$composeArgs = @("compose")
if ($WithHandoff) {
    $composeArgs += @("--profile", "handoff-llm")
}
$composeArgs += @("up", "-d")
if (-not $NoBuild) {
    $composeArgs += "--build"
}

Write-Host "[kinly] Starting Kinly stack (docker $($composeArgs -join ' '))..." -ForegroundColor Cyan
& docker @composeArgs
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to start Kinly stack. Check logs with: .\run.ps1 -Logs"
    exit $LASTEXITCODE
}

# 4. Wait for Backend readiness
Write-Host "[kinly] Waiting for backend readiness at http://localhost:$backendPort/ready ..." -ForegroundColor Cyan
$ready = $false
for ($i = 0; $i -lt 45; $i++) {
    try {
        $resp = Invoke-RestMethod "http://localhost:$backendPort/ready" -TimeoutSec 3
        if ($resp.status -eq "ready") {
            $ready = $true
            break
        }
    } catch {}
    Start-Sleep -Seconds 2
}

if (-not $ready) {
    Write-Warning "Backend did not report ready within 90s. Check logs with: docker compose logs backend"
}

# 5. Optional canonical dataset seeding (showcase accounts already auto-seed on startup)
if ($SeedDatasets) {
    Write-Host "[kinly] Seeding additional canonical dataset rows from /app/datasets..." -ForegroundColor Cyan
    docker compose exec backend python /app/database/seeds/seed_from_datasets.py --limit-caregivers 60 --limit-care-files 30 --limit-requests 30
}

Write-Host ""
Write-Host "============================================================" -ForegroundColor Green
Write-Host "  Kinly is running!" -ForegroundColor Green
Write-Host "============================================================" -ForegroundColor Green
Write-Host "  Web App          : http://localhost:$frontendPort"
Write-Host "  API Swagger Docs : http://localhost:$backendPort/docs"
Write-Host "  Matching Docs    : http://localhost:$matchingPort/docs"
Write-Host "  Fee Docs         : http://localhost:$feePort/docs"
if ($WithHandoff) {
    Write-Host "  Handoff LLM Docs : http://localhost:$handoffPort/docs"
}
Write-Host "  MinIO Console    : http://localhost:$minioUiPort"
Write-Host ""
Write-Host "  Showcase Logins (Password: KinlyDemo2026!)" -ForegroundColor Yellow
Write-Host "    Families   : family1@kinly.demo .. family5@kinly.demo"
Write-Host "    Caregivers : caregiver1@kinly.demo .. caregiver5@kinly.demo"
Write-Host "    Admins     : admin1@kinly.demo .. admin5@kinly.demo"
Write-Host "  Demo Script  : docs/demo-showcase.md"
Write-Host "  Stop Stack   : .\run.ps1 -Stop"
Write-Host "============================================================" -ForegroundColor Green
