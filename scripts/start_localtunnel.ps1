param(
  [int]$Port = 8000,
  [string]$Subdomain = "kkii304-zhihui"
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

$root = (Get-Location).Path
$runtimeDir = Join-Path $root ".public-run"
$toolsDir = Join-Path $runtimeDir "tunnel-tools"
$scriptPath = Join-Path $toolsDir "node_modules\localtunnel\bin\lt.js"
$stdoutPath = Join-Path $runtimeDir "localtunnel-persistent.out.log"
$stderrPath = Join-Path $runtimeDir "localtunnel-persistent.err.log"
$urlPath = Join-Path $runtimeDir "LOCALTUNNEL_URL.txt"
$pidPath = Join-Path $runtimeDir "localtunnel-persistent.pid"

New-Item -ItemType Directory -Force -Path $toolsDir | Out-Null
if (-not (Test-Path -LiteralPath $scriptPath)) {
  $npm = (Get-Command npm.cmd -ErrorAction Stop).Source
  & $npm install --prefix $toolsDir --no-save --no-package-lock localtunnel@2.0.2
  if ($LASTEXITCODE -ne 0) {
    throw "Failed to install localtunnel."
  }
}

$node = (Get-Command node.exe -ErrorAction Stop).Source
Set-Content -LiteralPath $stdoutPath -Value "" -Encoding UTF8
Set-Content -LiteralPath $stderrPath -Value "" -Encoding UTF8
$process = Start-Process `
  -FilePath $node `
  -ArgumentList @(
    $scriptPath,
    "--port", "$Port",
    "--subdomain", $Subdomain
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
  $match = [regex]::Match($content, "https://[a-z0-9-]+\.loca\.lt")
  if ($match.Success) {
    Set-Content -LiteralPath $urlPath -Value $match.Value -Encoding UTF8
    Write-Host "LocalTunnel started: pid=$($process.Id)"
    Write-Host $match.Value
    exit 0
  }
  if ($process.HasExited) {
    throw "localtunnel exited during startup. See $stderrPath"
  }
  Start-Sleep -Milliseconds 500
}
throw "localtunnel did not return a public URL within 45 seconds."
