param(
  [Parameter(Mandatory = $true)]
  [string]$PublicUrl,
  [string]$PageOrigin = "https://kkii304.github.io",
  [switch]$UseLocalData
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

$root = (Get-Location).Path
$python = Join-Path $root ".venv\Scripts\python.exe"
$runtimeDir = Join-Path $root ".public-run"
$stdoutPath = Join-Path $runtimeDir "app-persistent.out.log"
$stderrPath = Join-Path $runtimeDir "app-persistent.err.log"
$pidPath = Join-Path $runtimeDir "app-persistent.pid"

if (-not (Test-Path -LiteralPath $python)) {
  throw "Missing Python virtual environment."
}
New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null
Set-Content -LiteralPath $stdoutPath -Value "" -Encoding UTF8
Set-Content -LiteralPath $stderrPath -Value "" -Encoding UTF8

$env:APP_ENV = "production"
$env:APP_PUBLIC_URL = $PublicUrl.TrimEnd("/")
$env:COOKIE_SECURE = "true"
$env:COOKIE_SAMESITE = "none"
$env:CORS_ALLOW_ORIGINS = $PageOrigin.TrimEnd("/")
$env:TRUSTED_PROXY_HEADERS = "true"
$env:COLLAB_TRANSPORT = "http"
if ($UseLocalData) {
  $localData = Join-Path $root "local-data"
  if (-not (Test-Path -LiteralPath (Join-Path $localData "zhihui.db"))) {
    throw "Missing migrated local database: $localData\zhihui.db"
  }
  $env:USE_LOCAL_DATA = "true"
  $env:DATA_DIR = $localData
} else {
  Remove-Item Env:\USE_LOCAL_DATA -ErrorAction SilentlyContinue
}

$process = Start-Process `
  -FilePath $python `
  -ArgumentList @(
    "-m", "uvicorn", "app.main:app",
    "--host", "127.0.0.1",
    "--port", "8000",
    "--proxy-headers",
    "--forwarded-allow-ips", "127.0.0.1"
  ) `
  -WorkingDirectory $root `
  -RedirectStandardOutput $stdoutPath `
  -RedirectStandardError $stderrPath `
  -WindowStyle Hidden `
  -PassThru

Set-Content -LiteralPath $pidPath -Value $process.Id -Encoding ASCII
$deadline = (Get-Date).AddSeconds(45)
while ((Get-Date) -lt $deadline) {
  if ($process.HasExited) {
    throw "KnowledgeHub exited during startup. See $stderrPath"
  }
  try {
    $health = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/health" -TimeoutSec 3
    if ($health.status -eq "ok") {
      Write-Host "KnowledgeHub backend started: pid=$($process.Id)"
      exit 0
    }
  } catch {
    Start-Sleep -Milliseconds 500
  }
}
throw "KnowledgeHub did not become healthy within 45 seconds."
