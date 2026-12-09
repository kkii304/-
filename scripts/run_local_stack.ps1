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
$expectedUrl = $PublicUrl.TrimEnd("/")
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

function Test-PublicBackend {
  try {
    $response = Invoke-RestMethod `
      -Uri "$expectedUrl/api/health" `
      -TimeoutSec 12
    return $response.status -eq "ok"
  } catch {
    return $false
  }
}

function Get-BackendProcesses {
  return @(
    Get-CimInstance Win32_Process |
      Where-Object {
        $_.CommandLine -match "uvicorn\s+app\.main:app" -and
        $_.CommandLine -match "--port\s+$Port"
      }
  )
}

function Get-TunnelProcesses {
  return [bool](
    Get-CimInstance Win32_Process |
      Where-Object {
        $_.CommandLine -match "localtunnel" -and
        $_.CommandLine -match [regex]::Escape($Subdomain)
      }
  )
}

function Stop-TunnelProcesses {
  $processes = @(
    Get-CimInstance Win32_Process |
      Where-Object {
        $_.Name -eq "node.exe" -and
        $_.CommandLine -match "localtunnel" -and
        $_.CommandLine -match [regex]::Escape($Subdomain)
      }
  )
  foreach ($process in $processes) {
    Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
  }
}

function Start-TunnelAndValidate {
  Stop-TunnelProcesses
  Set-Content -LiteralPath $tunnelOut -Value "" -Encoding UTF8
  Set-Content -LiteralPath $tunnelErr -Value "" -Encoding UTF8
  $node = (Get-Command node.exe -ErrorAction Stop).Source
  $process = Start-Process `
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

  $deadline = (Get-Date).AddSeconds(60)
  $publicUrl = ""
  while ((Get-Date) -lt $deadline) {
    $content = @(
      Get-Content -LiteralPath $tunnelOut -Raw -ErrorAction SilentlyContinue
      Get-Content -LiteralPath $tunnelErr -Raw -ErrorAction SilentlyContinue
    ) -join "`n"
    $match = [regex]::Match($content, "https://[a-z0-9-]+\.loca\.lt")
    if ($match.Success) {
      $publicUrl = $match.Value.TrimEnd("/")
      break
    }
    if ($process.HasExited) {
      Write-SupervisorLog "tunnel_start_failed code=$($process.ExitCode)"
      return $false
    }
    Start-Sleep -Seconds 1
  }
  if ($publicUrl -ne $expectedUrl) {
    Write-SupervisorLog "tunnel_url_mismatch expected=$expectedUrl actual=$publicUrl"
    Stop-TunnelProcesses
    return $false
  }
  for ($attempt = 1; $attempt -le 20; $attempt++) {
    if (Test-PublicBackend) {
      Write-SupervisorLog "tunnel_ready url=$expectedUrl pid=$($process.Id)"
      return $true
    }
    if ($process.HasExited) {
      Write-SupervisorLog "tunnel_exited code=$($process.ExitCode)"
      return $false
    }
    Start-Sleep -Seconds 2
  }
  Write-SupervisorLog "tunnel_public_health_failed url=$expectedUrl"
  Stop-TunnelProcesses
  return $false
}

Write-SupervisorLog "supervisor_started"
$tunnelFailures = 0
while ($true) {
  try {
    if (-not (Test-Backend)) {
      Write-SupervisorLog "backend_restarting"
      foreach ($process in @(Get-BackendProcesses)) {
        Stop-Process -Id $process.ProcessId -Force -ErrorAction SilentlyContinue
      }
      Start-Sleep -Seconds 1
      & (Join-Path $root "scripts\start_preview_backend.ps1") `
        -PublicUrl $PublicUrl `
        -UseLocalData
    }

    $processRunning = Get-TunnelProcesses
    $publicHealthy = $false
    if ($processRunning) {
      $publicHealthy = Test-PublicBackend
    }
    if (-not $processRunning -or -not $publicHealthy) {
      $tunnelFailures += 1
      Write-SupervisorLog "tunnel_restarting process=$processRunning public=$publicHealthy failures=$tunnelFailures"
      if (-not (Test-Path -LiteralPath $tunnelScript)) {
        & (Join-Path $root "scripts\start_localtunnel.ps1") `
          -Port $Port `
          -Subdomain $Subdomain
      } elseif (Start-TunnelAndValidate) {
        $tunnelFailures = 0
      }
    } else {
      $tunnelFailures = 0
    }
  } catch {
    Write-SupervisorLog "error=$($_.Exception.Message)"
  }
  $delay = if ($tunnelFailures -gt 2) { 30 } else { 10 }
  Start-Sleep -Seconds $delay
}
