param()

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$statusFile = Join-Path (Get-Location).Path ".public-run\status.json"
if (-not (Test-Path -LiteralPath $statusFile)) {
  Write-Host "No public deployment status file was found."
  exit 0
}

$status = Get-Content -LiteralPath $statusFile -Encoding UTF8 | ConvertFrom-Json
foreach ($property in @("app_pid", "caddy_pid", "tunnel_pid", "cloudflared_pid")) {
  $pidValue = $status.$property
  if ($pidValue) {
    try {
      $null = & taskkill.exe /PID ([int]$pidValue) /T /F 2>$null
    } catch {
      Stop-Process -Id ([int]$pidValue) -Force -ErrorAction SilentlyContinue
    }
  }
}
Remove-Item -LiteralPath $statusFile -Force
Write-Host "Public KnowledgeHub processes stopped."
