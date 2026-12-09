param(
  [string]$PublicUrl = "https://zhihui-kkii304-prod.loca.lt"
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

$root = (Get-Location).Path
$startup = Join-Path $env:APPDATA `
  "Microsoft\Windows\Start Menu\Programs\Startup"
$shortcutPath = Join-Path $startup "KnowledgeHubLocalStack.lnk"
New-Item -ItemType Directory -Force -Path $startup | Out-Null

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$shortcut.Arguments = (
  '-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass ' +
  "-File `"$root\scripts\run_local_stack.ps1`" " +
  "-PublicUrl `"$PublicUrl`""
)
$shortcut.WorkingDirectory = $root
$shortcut.WindowStyle = 7
$shortcut.Description = "KnowledgeHub local backend and fixed tunnel"
$shortcut.Save()

$supervisor = @(
  Get-CimInstance Win32_Process |
    Where-Object { $_.CommandLine -match "run_local_stack\.ps1" }
)
if (-not $supervisor) {
  $command = (
    "`"$($shortcut.TargetPath)`" $($shortcut.Arguments)"
  )
  $null = $shell.Run($command, 0, $false)
}

Write-Host "Startup shortcut installed: $shortcutPath"
Write-Host "Public URL: $PublicUrl"
