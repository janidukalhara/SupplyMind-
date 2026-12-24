# Run in a newly extracted release, with your previous SupplyMind database running.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$ExistingPath)
$ErrorActionPreference = 'Stop'
$old = (Resolve-Path -LiteralPath $ExistingPath).Path
if ($PSScriptRoot -eq $old -or (Test-Path -LiteralPath "$PSScriptRoot\.env")) {
  throw 'Use a freshly extracted release in a separate directory. No files were changed.'
}
if (-not (Test-Path -LiteralPath "$old\.env") -or -not (Test-Path -LiteralPath "$old\compose.yaml")) {
  throw 'The old SupplyMind directory needs both compose.yaml and .env.'
}
if ($env:COMPOSE_FILE -or $env:COMPOSE_PROJECT_NAME -or $env:DB_PASSWORD -or $env:ADMIN_PASSWORD -or $env:ENGINE_KEY) {
  throw 'Use a clean PowerShell session. Compose or secret overrides are set.'
}
$lines = Get-Content -LiteralPath "$old\.env"
if ($lines -match '^(COMPOSE_PROJECT_NAME|COMPOSE_FILE)=') { throw 'Custom Compose project. Follow docs/BUSINESS.md for manual upgrade.' }
if (-not ($lines -match '^ENGINE_KEY=.{32,}$')) { throw 'Set a secure ENGINE_KEY of at least 32 characters in the old .env before upgrade.' }
Push-Location -LiteralPath $old
try {
  $db = docker compose ps -q db
  if ($LASTEXITCODE -ne 0 -or -not $db) { throw 'Start the old database with docker compose up -d db first.' }
  $info = docker inspect $db | ConvertFrom-Json
  $project = $info[0].Config.Labels.'com.docker.compose.project'
  if ($LASTEXITCODE -ne 0 -or $project -notmatch '^[a-z0-9][a-z0-9_-]*$') { throw 'Unable to identify the original Compose project.' }
  $file = 'supplymind-' + [guid]::NewGuid().ToString('N') + '.dump'
  $backup = Join-Path $env:USERPROFILE $file
  docker exec $db pg_dump -U supply -d supply -Fc -f "/tmp/$file"
  if ($LASTEXITCODE -ne 0) { throw 'Backup failed. Upgrade stopped.' }
  docker exec $db pg_restore -l "/tmp/$file" | Out-Null
  if ($LASTEXITCODE -ne 0) { throw 'Backup catalogue check failed.' }
  docker cp "${db}:/tmp/$file" "$backup"
  if ($LASTEXITCODE -ne 0 -or (Get-Item -LiteralPath $backup).Length -eq 0) { throw 'Backup copy failed.' }
  docker exec $db rm "/tmp/$file"
  Write-Host "Keep this private database backup safe: $backup"
} finally { Pop-Location }
Copy-Item -LiteralPath "$old\.env" -Destination "$PSScriptRoot\.env"
Add-Content -LiteralPath "$PSScriptRoot\.env" -Value "`r`nCOMPOSE_PROJECT_NAME=$project" -Encoding ASCII
Write-Host "Reusing Docker project $project. Keep using the new folder after upgrade."
& "$PSScriptRoot\setup.ps1"
