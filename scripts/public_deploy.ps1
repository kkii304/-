param(
  [int]$AppPort = 8000,
  [int]$CollabPort = 8090,
  [int]$WebPort = 8080,
  [ValidateSet("auto", "cloudflare", "tunnelmole", "localtunnel", "localhostrun")]
  [string]$TunnelProvider = "tunnelmole",
  [string]$PublicUrl = "",
  [switch]$SkipDownload,
  [switch]$SkipPublicCheck
)

$ErrorActionPreference = "Stop"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

$root = (Get-Location).Path
$python = Join-Path $root ".venv\Scripts\python.exe"
$runtimeDir = Join-Path $root ".public-run"
$toolsDir = Join-Path $root "tools"
$downloadDir = Join-Path $runtimeDir "downloads"
$envFile = Join-Path $root ".env.public"
$statusFile = Join-Path $runtimeDir "status.json"
$cloudflared = Join-Path $toolsDir "cloudflared.exe"
$caddy = Join-Path $toolsDir "caddy.exe"

if (-not (Test-Path -LiteralPath $python)) {
  throw "Missing .venv. Create it and install requirements first."
}
if (-not (Test-Path -LiteralPath (Join-Path $root "collab\node_modules"))) {
  throw "Missing collaboration dependencies. Run npm.cmd ci in the collab folder."
}
New-Item -ItemType Directory -Force -Path $runtimeDir, $downloadDir, $toolsDir | Out-Null
if (Test-Path -LiteralPath $statusFile) {
  throw "A public deployment may already be running. Run scripts\public_stop.ps1 first."
}

function Find-WinGetExecutable {
  param([string]$FileName)
  $packageRoot = Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages"
  if (-not (Test-Path -LiteralPath $packageRoot)) {
    return $null
  }
  return Get-ChildItem -LiteralPath $packageRoot -Filter $FileName -Recurse -File `
    -ErrorAction SilentlyContinue |
    Select-Object -First 1
}

function Ensure-DeploymentTool {
  param(
    [string]$Destination,
    [string]$FileName,
    [string]$CommandName,
    [string]$WinGetId
  )
  if (Test-Path -LiteralPath $Destination) {
    return
  }
  $command = Get-Command $CommandName -ErrorAction SilentlyContinue
  if ($command) {
    Copy-Item -LiteralPath $command.Source -Destination $Destination
    return
  }
  $installed = Find-WinGetExecutable -FileName $FileName
  if (-not $installed) {
    if (-not (Get-Command winget -ErrorAction SilentlyContinue)) {
      throw "Missing $FileName and winget is unavailable."
    }
    Write-Host "Installing $CommandName with winget..."
    & winget install `
      --id $WinGetId `
      --exact `
      --scope user `
      --silent `
      --accept-package-agreements `
      --accept-source-agreements
    if ($LASTEXITCODE -ne 0) {
      throw "winget failed to install $CommandName."
    }
    $installed = Find-WinGetExecutable -FileName $FileName
  }
  if (-not $installed) {
    throw "Could not locate the installed $FileName."
  }
  Copy-Item -LiteralPath $installed.FullName -Destination $Destination
}

if (-not $SkipDownload -and $TunnelProvider -in @("auto", "cloudflare")) {
  Ensure-DeploymentTool `
    -Destination $cloudflared `
    -FileName "cloudflared.exe" `
    -CommandName "cloudflared" `
    -WinGetId "Cloudflare.cloudflared"
}
if (-not $SkipDownload) {
  Ensure-DeploymentTool `
    -Destination $caddy `
    -FileName "caddy.exe" `
    -CommandName "caddy" `
    -WinGetId "CaddyServer.Caddy"
}
if (-not (Test-Path -LiteralPath $caddy)) {
  throw "Caddy is required."
}
if (
  $TunnelProvider -in @("auto", "cloudflare") -and
  -not (Test-Path -LiteralPath $cloudflared)
) {
  throw "Cloudflare Tunnel is required for the selected provider."
}

$tunnelOut = Join-Path $runtimeDir "tunnel.out.log"
$tunnelErr = Join-Path $runtimeDir "tunnel.err.log"
$caddyOut = Join-Path $runtimeDir "caddy.out.log"
$caddyErr = Join-Path $runtimeDir "caddy.err.log"
$appOut = Join-Path $runtimeDir "app.out.log"
$appErr = Join-Path $runtimeDir "app.err.log"
foreach ($logFile in @($tunnelOut, $tunnelErr, $caddyOut, $caddyErr, $appOut, $appErr)) {
  Set-Content -LiteralPath $logFile -Value "" -Encoding UTF8
}

$started = New-Object System.Collections.Generic.List[object]
function Stop-StartedProcesses {
  foreach ($process in $started) {
    if ($process -and -not $process.HasExited) {
      try {
        $null = & taskkill.exe /PID $process.Id /T /F 2>$null
      } catch {
        Stop-Process -Id $process.Id -Force -ErrorAction SilentlyContinue
      }
    }
  }
}

if (-not ("KnowledgeHubTunnelLauncher" -as [type])) {
  Add-Type -TypeDefinition @'
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.RegularExpressions;

public static class KnowledgeHubTunnelLauncher
{
    private static readonly object Gate = new object();

    private static void AppendLine(string path, string line, string urlPath, string urlPattern)
    {
        if (line == null) return;
        lock (Gate)
        {
            File.AppendAllText(path, line + Environment.NewLine, Encoding.UTF8);
            Match match = Regex.Match(line, urlPattern);
            if (match.Success)
            {
                File.WriteAllText(urlPath, match.Value, Encoding.UTF8);
            }
        }
    }

    public static Process Start(
        string executable,
        string arguments,
        string stdoutPath,
        string stderrPath,
        string urlPath,
        string urlPattern)
    {
        ProcessStartInfo startInfo = new ProcessStartInfo(executable, arguments);
        startInfo.UseShellExecute = false;
        startInfo.CreateNoWindow = true;
        startInfo.RedirectStandardOutput = true;
        startInfo.RedirectStandardError = true;
        Process process = new Process();
        process.StartInfo = startInfo;
        process.OutputDataReceived += delegate(object sender, DataReceivedEventArgs e)
        {
            AppendLine(stdoutPath, e.Data, urlPath, urlPattern);
        };
        process.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e)
        {
            AppendLine(stderrPath, e.Data, urlPath, urlPattern);
        };
        process.Start();
        process.BeginOutputReadLine();
        process.BeginErrorReadLine();
        return process;
    }
}
'@
}

$env:LOCAL_WEB_PORT = "$WebPort"
$env:LOCAL_APP_PORT = "$AppPort"
$env:LOCAL_COLLAB_PORT = "$CollabPort"
Write-Host "Starting reverse proxy..."
$caddyProcess = Start-Process `
  -FilePath $caddy `
  -ArgumentList @("run", "--config", (Join-Path $root "deploy\Caddy.local"), "--adapter", "caddyfile") `
  -WorkingDirectory $root `
  -RedirectStandardOutput $caddyOut `
  -RedirectStandardError $caddyErr `
  -WindowStyle Hidden `
  -PassThru
$started.Add($caddyProcess)

try {
  $publicUrl = $PublicUrl.Trim().TrimEnd("/")
  if ($publicUrl -and -not $publicUrl.StartsWith("https://")) {
    throw "PublicUrl must use https://"
  }
  $tunnelProcess = $null
  $selectedProvider = if ($publicUrl) { "external" } else { $TunnelProvider }

  if (-not $publicUrl -and $TunnelProvider -in @("auto", "cloudflare")) {
    Write-Host "Opening Cloudflare quick tunnel..."
    $tunnelProcess = Start-Process `
      -FilePath $cloudflared `
      -ArgumentList @("tunnel", "--no-autoupdate", "--url", "http://127.0.0.1:$WebPort") `
      -RedirectStandardOutput $tunnelOut `
      -RedirectStandardError $tunnelErr `
      -WindowStyle Hidden `
      -PassThru
    $started.Add($tunnelProcess)

    $deadline = (Get-Date).AddSeconds(25)
    while ((Get-Date) -lt $deadline) {
      $content = @(
        Get-Content -LiteralPath $tunnelOut -ErrorAction SilentlyContinue
        Get-Content -LiteralPath $tunnelErr -ErrorAction SilentlyContinue
      ) -join "`n"
      $match = [regex]::Match($content, "https://[a-z0-9-]+\.trycloudflare\.com")
      if ($match.Success) {
        $publicUrl = $match.Value
        $selectedProvider = "cloudflare"
        break
      }
      if ($tunnelProcess.HasExited) {
        break
      }
      Start-Sleep -Milliseconds 500
    }
    if (-not $publicUrl) {
      if ($tunnelProcess -and -not $tunnelProcess.HasExited) {
        Stop-Process -Id $tunnelProcess.Id -Force -ErrorAction SilentlyContinue
      }
      $cloudflareError = @(
        Get-Content -LiteralPath $tunnelOut -ErrorAction SilentlyContinue
        Get-Content -LiteralPath $tunnelErr -ErrorAction SilentlyContinue
      ) -join "`n"
      if ($TunnelProvider -eq "cloudflare") {
        throw "Cloudflare Tunnel did not return a URL. $cloudflareError"
      }
      Write-Host "Cloudflare quick tunnel is unavailable; falling back to localtunnel."
      Set-Content -LiteralPath $tunnelOut -Value "" -Encoding UTF8
      Set-Content -LiteralPath $tunnelErr -Value "" -Encoding UTF8
    }
  }

  if (-not $publicUrl -and $TunnelProvider -in @("auto", "tunnelmole")) {
    $nodePath = (Get-Command node.exe -ErrorAction SilentlyContinue).Source
    $npmPath = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
    if (-not $nodePath -or -not $npmPath) {
      if ($TunnelProvider -eq "tunnelmole") {
        throw "Node.js and npm are required for Tunnelmole."
      }
    } else {
      Write-Host "Opening Tunnelmole..."
      $tunnelTools = Join-Path $runtimeDir "tunnel-tools"
      $tmScript = Join-Path $tunnelTools "node_modules\tunnelmole\dist\bin\tunnelmole.js"
      if (-not (Test-Path -LiteralPath $tmScript)) {
        $cachedTm = Get-ChildItem `
          -LiteralPath (Join-Path $env:LOCALAPPDATA "npm-cache\_npx") `
          -Filter "tunnelmole.js" `
          -Recurse `
          -File `
          -ErrorAction SilentlyContinue |
          Where-Object { $_.FullName -match "\\tunnelmole\\dist\\bin\\tunnelmole\.js$" } |
          Sort-Object LastWriteTime -Descending |
          Select-Object -First 1
        if ($cachedTm) {
          $tmScript = $cachedTm.FullName
        } else {
          New-Item -ItemType Directory -Force -Path $tunnelTools | Out-Null
          & $npmPath install `
            --prefix $tunnelTools `
            --no-save `
            --no-package-lock `
            "tunnelmole"
          if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $tmScript)) {
            if ($TunnelProvider -eq "tunnelmole") {
              throw "Failed to install Tunnelmole."
            }
          }
        }
      }
      if (Test-Path -LiteralPath $tmScript) {
        $tunnelUrlFile = Join-Path $runtimeDir "tunnel.url"
        Remove-Item -LiteralPath $tunnelUrlFile -Force -ErrorAction SilentlyContinue
        Set-Content -LiteralPath $tunnelOut -Value "" -Encoding UTF8
        Set-Content -LiteralPath $tunnelErr -Value "" -Encoding UTF8
        $tunnelProcess = [KnowledgeHubTunnelLauncher]::Start(
          $nodePath,
          ('"' + $tmScript + '" ' + $WebPort),
          $tunnelOut,
          $tunnelErr,
          $tunnelUrlFile,
          "https://[a-z0-9.-]+\.tunnelmole\.net"
        )
        $started.Add($tunnelProcess)
        $selectedProvider = "tunnelmole"

        $deadline = (Get-Date).AddSeconds(45)
        while ((Get-Date) -lt $deadline) {
          if (Test-Path -LiteralPath $tunnelUrlFile) {
            $publicUrl = (Get-Content -LiteralPath $tunnelUrlFile -Raw -Encoding UTF8).Trim()
          }
          if ($publicUrl) {
            break
          }
          if ($tunnelProcess.HasExited) {
            break
          }
          Start-Sleep -Milliseconds 500
        }
        if (-not $publicUrl) {
          if ($tunnelProcess -and -not $tunnelProcess.HasExited) {
            Stop-Process -Id $tunnelProcess.Id -Force -ErrorAction SilentlyContinue
          }
          if ($TunnelProvider -eq "tunnelmole") {
            throw "Tunnelmole did not return a public URL."
          }
          Write-Host "Tunnelmole is unavailable; falling back to localtunnel."
        }
      }
    }
  }

  if (
    -not $publicUrl -and
    $TunnelProvider -in @("auto", "localtunnel")
  ) {
    $nodePath = (Get-Command node.exe -ErrorAction SilentlyContinue).Source
    $npmPath = (Get-Command npm.cmd -ErrorAction SilentlyContinue).Source
    if (-not $nodePath -or -not $npmPath) {
      if ($TunnelProvider -eq "localtunnel") {
        throw "Node.js and npm are required for localtunnel."
      }
    } else {
      Write-Host "Opening localtunnel..."
      $tunnelTools = Join-Path $runtimeDir "tunnel-tools"
      $ltScript = Join-Path $tunnelTools "node_modules\localtunnel\bin\lt.js"
      if (-not (Test-Path -LiteralPath $ltScript)) {
        $cachedLt = Get-ChildItem `
          -LiteralPath (Join-Path $env:LOCALAPPDATA "npm-cache\_npx") `
          -Filter "lt.js" `
          -Recurse `
          -File `
          -ErrorAction SilentlyContinue |
          Where-Object { $_.FullName -match "\\localtunnel\\bin\\lt\.js$" } |
          Sort-Object LastWriteTime -Descending |
          Select-Object -First 1
        if ($cachedLt) {
          $ltScript = $cachedLt.FullName
        } else {
          New-Item -ItemType Directory -Force -Path $tunnelTools | Out-Null
          & $npmPath install `
            --prefix $tunnelTools `
            --no-save `
            --no-package-lock `
            "localtunnel@2.0.2"
          if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $ltScript)) {
            if ($TunnelProvider -eq "localtunnel") {
              throw "Failed to install localtunnel."
            }
          }
        }
      }
      if (Test-Path -LiteralPath $ltScript) {
        $tunnelUrlFile = Join-Path $runtimeDir "tunnel.url"
        Remove-Item -LiteralPath $tunnelUrlFile -Force -ErrorAction SilentlyContinue
        Set-Content -LiteralPath $tunnelOut -Value "" -Encoding UTF8
        Set-Content -LiteralPath $tunnelErr -Value "" -Encoding UTF8
        $tunnelProcess = [KnowledgeHubTunnelLauncher]::Start(
          $nodePath,
          ('"' + $ltScript + '" --port ' + $WebPort),
          $tunnelOut,
          $tunnelErr,
          $tunnelUrlFile,
          "https://[a-z0-9-]+\.loca\.lt"
        )
        $started.Add($tunnelProcess)
        $selectedProvider = "localtunnel"

        $deadline = (Get-Date).AddSeconds(30)
        while ((Get-Date) -lt $deadline) {
          if (Test-Path -LiteralPath $tunnelUrlFile) {
            $publicUrl = (Get-Content -LiteralPath $tunnelUrlFile -Raw -Encoding UTF8).Trim()
          }
          if ($publicUrl) {
            break
          }
          if ($tunnelProcess.HasExited) {
            break
          }
          Start-Sleep -Milliseconds 500
        }
        if (-not $publicUrl) {
          if ($tunnelProcess -and -not $tunnelProcess.HasExited) {
            Stop-Process -Id $tunnelProcess.Id -Force -ErrorAction SilentlyContinue
          }
          if ($TunnelProvider -eq "localtunnel") {
            throw "localtunnel did not return a public URL."
          }
          Write-Host "localtunnel is unavailable; falling back to localhost.run."
        }
      }
    }
  }

  if (-not $publicUrl) {
    $sshPath = (Get-Command ssh.exe -ErrorAction SilentlyContinue).Source
    if (-not $sshPath) {
      throw "Neither Cloudflare Tunnel nor OpenSSH is available."
    }
    Write-Host "Opening localhost.run tunnel..."
    $tunnelUrlFile = Join-Path $runtimeDir "tunnel.url"
    Remove-Item -LiteralPath $tunnelUrlFile -Force -ErrorAction SilentlyContinue
    Set-Content -LiteralPath $tunnelOut -Value "" -Encoding UTF8
    Set-Content -LiteralPath $tunnelErr -Value "" -Encoding UTF8
    $tunnelArguments = (
      "-T -o StrictHostKeyChecking=no -o ServerAliveInterval=30 " +
      "-o ExitOnForwardFailure=yes -R 80:localhost:$WebPort nokey@localhost.run"
    )
    $tunnelProcess = [KnowledgeHubTunnelLauncher]::Start(
      $sshPath,
      $tunnelArguments,
      $tunnelOut,
      $tunnelErr,
      $tunnelUrlFile,
      "https://[a-z0-9.-]+\.lhr\.life"
    )
    $started.Add($tunnelProcess)
    $selectedProvider = "localhostrun"

    $deadline = (Get-Date).AddSeconds(75)
    while ((Get-Date) -lt $deadline) {
      if (Test-Path -LiteralPath $tunnelUrlFile) {
        $publicUrl = (Get-Content -LiteralPath $tunnelUrlFile -Raw -Encoding UTF8).Trim()
      }
      if ($publicUrl) {
        break
      }
      if ($tunnelProcess.HasExited) {
        break
      }
      Start-Sleep -Milliseconds 500
    }
    if (-not $publicUrl) {
      throw "localhost.run did not return a public URL. See $tunnelErr"
    }
  }

  $collabSecret = ""
  if (Test-Path -LiteralPath $envFile) {
    $existing = Get-Content -LiteralPath $envFile -Encoding UTF8
    $secretLine = $existing | Where-Object { $_ -match "^COLLAB_SECRET=(.+)$" } |
      Select-Object -First 1
    if ($secretLine) {
      $collabSecret = ($secretLine -split "=", 2)[1]
    }
  }
  if ($collabSecret.Length -lt 32) {
    $secretBytes = New-Object byte[] 48
    $rng = [Security.Cryptography.RandomNumberGenerator]::Create()
    $rng.GetBytes($secretBytes)
    $rng.Dispose()
    $collabSecret = [Convert]::ToBase64String($secretBytes)
  }

  $hostName = ([Uri]$publicUrl).Host
  $envLines = @(
    "APP_NAME=知汇 KnowledgeHub",
    "APP_ENV=production",
    "HOST=127.0.0.1",
    "PORT=$AppPort",
    "COOKIE_SECURE=true",
    "DATA_DIR=./data",
    "DATABASE_URL=",
    "S3_BUCKET=",
    "S3_ENDPOINT_URL=",
    "S3_REGION=auto",
    "S3_ACCESS_KEY_ID=",
    "S3_SECRET_ACCESS_KEY=",
    "SESSION_TTL_HOURS=168",
    "OCR_BACKEND=auto",
    "OCR_TIMEOUT_SECONDS=120",
    "OCR_MAX_PAGES=300",
    "SEVEN_ZIP_PATH=./tools/7z.exe",
    "COLLAB_ENABLED=true",
    "COLLAB_PORT=$CollabPort",
    "COLLAB_WS_URL=wss://$hostName/collaboration",
    "COLLAB_TRANSPORT=http",
    "COLLAB_SECRET=$collabSecret",
    "APP_PUBLIC_URL=$publicUrl",
    "REQUIRE_EMAIL_VERIFICATION=false",
    "TRUSTED_PROXY_HEADERS=true"
  )
  Set-Content -LiteralPath $envFile -Value $envLines -Encoding UTF8

  $previousEnvFile = $env:ZHIHUI_ENV_FILE
  $env:ZHIHUI_ENV_FILE = $envFile
  Write-Host "Starting KnowledgeHub..."
  $appProcess = Start-Process `
    -FilePath $python `
    -ArgumentList @(
      "-m", "uvicorn", "app.main:app",
      "--host", "127.0.0.1",
      "--port", "$AppPort",
      "--proxy-headers",
      "--forwarded-allow-ips", "127.0.0.1"
    ) `
    -WorkingDirectory $root `
    -RedirectStandardOutput $appOut `
    -RedirectStandardError $appErr `
    -WindowStyle Hidden `
    -PassThru
  if ($null -eq $previousEnvFile) {
    Remove-Item Env:\ZHIHUI_ENV_FILE -ErrorAction SilentlyContinue
  } else {
    $env:ZHIHUI_ENV_FILE = $previousEnvFile
  }
  $started.Add($appProcess)

  $healthUrl = "http://127.0.0.1:$AppPort/api/health"
  $deadline = (Get-Date).AddSeconds(45)
  $healthy = $false
  while ((Get-Date) -lt $deadline) {
    if ($appProcess.HasExited) {
      throw "KnowledgeHub exited during startup. See $appErr"
    }
    try {
      $health = Invoke-RestMethod -Uri $healthUrl -TimeoutSec 3
      if ($health.status -eq "ok") {
        $healthy = $true
        break
      }
    } catch {
      Start-Sleep -Milliseconds 500
    }
  }
  if (-not $healthy) {
    throw "KnowledgeHub did not become healthy within 45 seconds."
  }

  $status = @{
    public_url = $publicUrl
    tunnel_provider = $selectedProvider
    app_port = $AppPort
    collab_port = $CollabPort
    web_port = $WebPort
    started_at = (Get-Date).ToUniversalTime().ToString("o")
    tunnel_pid = if ($tunnelProcess) { $tunnelProcess.Id } else { $null }
    caddy_pid = $caddyProcess.Id
    app_pid = $appProcess.Id
  }
  $status | ConvertTo-Json | Set-Content -LiteralPath $statusFile -Encoding UTF8
  Set-Content -LiteralPath (Join-Path $runtimeDir "PUBLIC_URL.txt") -Value $publicUrl -Encoding UTF8

  $publicHealthy = $false
  if (-not $SkipPublicCheck) {
    Write-Host "Waiting for the public HTTPS endpoint..."
    $deadline = (Get-Date).AddSeconds(60)
    while ((Get-Date) -lt $deadline) {
      try {
        $publicHealth = Invoke-RestMethod -Uri "$publicUrl/api/health" -TimeoutSec 8
        if ($publicHealth.status -eq "ok") {
          $publicHealthy = $true
          break
        }
      } catch {
        Start-Sleep -Seconds 2
      }
    }
  }

  Write-Host ""
  if ($publicHealthy) {
    Write-Host "KnowledgeHub public HTTPS check passed:"
  } elseif ($SkipPublicCheck) {
    Write-Host "KnowledgeHub is running; public endpoint check was skipped:"
  } else {
    Write-Host "KnowledgeHub processes are running, but the quick Tunnel is not reachable yet:"
  }
  Write-Host $publicUrl
  Write-Host ""
  Write-Host "Tunnel provider: $selectedProvider"
  Write-Host "This temporary URL remains available while this computer, the KnowledgeHub"
  Write-Host "process, and the tunnel stay running. A stable custom domain requires a"
  Write-Host "managed tunnel or a Linux server deployment."
} catch {
  Stop-StartedProcesses
  throw
}
