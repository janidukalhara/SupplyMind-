$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Start Docker Desktop with Linux containers first.' }
if (-not (Test-Path .env)) {
  function New-SupplyMindSecret {
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
      $bytes = New-Object byte[] 24
      $rng.GetBytes($bytes)
      return [System.BitConverter]::ToString($bytes).Replace('-','')
    } finally { $rng.Dispose() }
  }
  @("ADMIN_PASSWORD=$(New-SupplyMindSecret)", "DB_PASSWORD=$(New-SupplyMindSecret)", "ENGINE_KEY=$(New-SupplyMindSecret)") | Set-Content -Path .env -Encoding ASCII
}
$env:COMPOSE_PARALLEL_LIMIT='1'
$apiPort = if ($env:API_PORT) { $env:API_PORT } else { "18080" }
if (-not $env:API_PORT) { foreach ($line in Get-Content .env) { if ($line -match "^API_PORT=([0-9]+)$") { $apiPort = $Matches[1] } } }
docker compose up --build -d
if ($LASTEXITCODE -ne 0) { throw 'Startup failed. Review docker compose logs.' }
for ($i=0; $i -lt 120; $i++) {
  try {
    if ((Invoke-RestMethod "http://127.0.0.1:$apiPort/health" -TimeoutSec 3).ready) {
      Write-Host 'Open http://localhost:3000 and sign in as admin. Read ADMIN_PASSWORD from the private .env file.'
      return
    }
  } catch {}
  Start-Sleep 2
}
throw 'API is still unavailable. Check docker compose logs api engine.'
