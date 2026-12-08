param(
  [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

$root = (Get-Location).Path
$cloudflared = Join-Path $root "tools\cloudflared.exe"
$runtimeDir = Join-Path $root ".public-run"
$stdoutPath = Join-Path $runtimeDir "cloudflared-persistent.out.log"
$stderrPath = Join-Path $runtimeDir "cloudflared-persistent.err.log"
$urlPath = Join-Path $runtimeDir "CLOUDFLARE_URL.txt"
$pidPath = Join-Path $runtimeDir "cloudflared-persistent.pid"

if (-not (Test-Path -LiteralPath $cloudflared)) {
  throw "Missing tools\cloudflared.exe."
}
New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null
Set-Content -LiteralPath $stdoutPath -Value "" -Encoding UTF8
Set-Content -LiteralPath $stderrPath -Value "" -Encoding UTF8

$process = Start-Process `
  -FilePath $cloudflared `
  -ArgumentList @(
    "tunnel",
    "--no-autoupdate",
    "--protocol", "http2",
    "--url", "http://127.0.0.1:$Port"
  ) `
  -WorkingDirectory $root `
  -RedirectStandardOutput $stdoutPath `
  -RedirectStandardError $stderrPath `
  -WindowStyle Hidden `
  -PassThru

Set-Content -LiteralPath $pidPath -Value $process.Id -Encoding ASCII
$deadline = (Get-Date).AddSeconds(45)
while ((Get-Date) -lt $deadline) {
  $content = @(
    Get-Content -LiteralPath $stdoutPath -Raw -ErrorAction SilentlyContinue
    Get-Content -LiteralPath $stderrPath -Raw -ErrorAction SilentlyContinue
  ) -join "`n"
  $match = [regex]::Match($content, "https://[a-z0-9-]+\.trycloudflare\.com")
  if ($match.Success) {
    Set-Content -LiteralPath $urlPath -Value $match.Value -Encoding UTF8
    Write-Host "Cloudflare tunnel started: pid=$($process.Id)"
    Write-Host $match.Value
    exit 0
  }
  if ($process.HasExited) {
    throw "cloudflared exited during startup. See $stderrPath"
  }
  Start-Sleep -Milliseconds 500
}
throw "cloudflared did not return a public URL within 45 seconds."
