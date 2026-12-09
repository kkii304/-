param(
  [string]$PublicUrl = "https://zhihui-kkii304-prod.loca.lt",
  [int]$Port = 8000,
  [string]$Subdomain = "zhihui-kkii304-prod"
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

$root = (Get-Location).Path
$runtimeDir = Join-Path $root ".public-run"
$supervisorLog = Join-Path $runtimeDir "local-stack-supervisor.log"
$tunnelScript = Join-Path $runtimeDir "tunnel-tools\node_modules\localtunnel\bin\lt.js"
$tunnelOut = Join-Path $runtimeDir "localtunnel-supervised.out.log"
$tunnelErr = Join-Path $runtimeDir "localtunnel-supervised.err.log"
$mutex = New-Object System.Threading.Mutex(
  $false,
  "Local\KnowledgeHubLocalStackSupervisor"
)
if (-not $mutex.WaitOne(0)) {
  exit 0
}

New-Item -ItemType Directory -Force -Path $runtimeDir | Out-Null

function Write-SupervisorLog {
  param([string]$Message)
  $line = "$(Get-Date -Format o) $Message"
  Add-Content -LiteralPath $supervisorLog -Value $line -Encoding UTF8
}

function Test-Backend {
  try {
    $response = Invoke-RestMethod `
      -Uri "http://127.0.0.1:$Port/api/health" `
      -TimeoutSec 5
    return $response.status -eq "ok"
  } catch {
    return $false
  }
}

function Test-Tunnel {
  return [bool](
    Get-CimInstance Win32_Process |
      Where-Object {
        $_.CommandLine -match "localtunnel" -and
        $_.CommandLine -match [regex]::Escape($Subdomain)
      }
  )
}

Write-SupervisorLog "supervisor_started"
while ($true) {
  try {
    if (-not (Test-Backend)) {
      Write-SupervisorLog "backend_restarting"
      & (Join-Path $root "scripts\start_preview_backend.ps1") `
        -PublicUrl $PublicUrl `
        -UseLocalData
    }

    if (-not (Test-Tunnel)) {
      Write-SupervisorLog "tunnel_restarting"
      if (-not (Test-Path -LiteralPath $tunnelScript)) {
        & (Join-Path $root "scripts\start_localtunnel.ps1") `
          -Port $Port `
          -Subdomain $Subdomain
      } else {
        $node = (Get-Command node.exe -ErrorAction Stop).Source
        Set-Content -LiteralPath $tunnelOut -Value "" -Encoding UTF8
        Set-Content -LiteralPath $tunnelErr -Value "" -Encoding UTF8
        $tunnel = Start-Process `
          -FilePath $node `
          -ArgumentList @(
            $tunnelScript,
            "--port", "$Port",
            "--subdomain", $Subdomain
          ) `
          -WorkingDirectory $root `
          -RedirectStandardOutput $tunnelOut `
          -RedirectStandardError $tunnelErr `
          -WindowStyle Hidden `
          -PassThru
        $tunnel.WaitForExit()
        Write-SupervisorLog "tunnel_exited code=$($tunnel.ExitCode)"
      }
    }
  } catch {
    Write-SupervisorLog "error=$($_.Exception.Message)"
  }
  Start-Sleep -Seconds 10
}
