param(
  [Parameter(Mandatory = $true)]
  [string]$ApiBase,
  [string]$Remote = "origin",
  [string]$Branch = "gh-pages"
)

$ErrorActionPreference = "Stop"
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)

$root = (Get-Location).Path
$staticDir = Join-Path $root "static"
$buildDir = Join-Path $root ".pages-build"
$worktreeDir = Join-Path $root ".pages-worktree"
$parsedApi = [Uri]$ApiBase

if ($parsedApi.Scheme -ne "https" -or -not $parsedApi.Host) {
  throw "ApiBase must be an HTTPS URL."
}
if (-not (Test-Path -LiteralPath $staticDir)) {
  throw "Missing static frontend directory."
}

function Assert-WorkspacePath {
  param([string]$Path)
  $resolved = [IO.Path]::GetFullPath($Path)
  $rootPrefix = $root.TrimEnd('\') + '\'
  if (-not $resolved.StartsWith($rootPrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to modify a path outside the workspace: $resolved"
  }
  return $resolved
}

$buildDir = Assert-WorkspacePath $buildDir
$worktreeDir = Assert-WorkspacePath $worktreeDir
if (Test-Path -LiteralPath $buildDir) {
  Remove-Item -LiteralPath $buildDir -Recurse -Force
}
if (Test-Path -LiteralPath $worktreeDir) {
  $registered = git worktree list --porcelain |
    Select-String -SimpleMatch "worktree $worktreeDir"
  if ($registered) {
    git worktree remove --force $worktreeDir
  } else {
    Remove-Item -LiteralPath $worktreeDir -Recurse -Force
  }
}

New-Item -ItemType Directory -Path $buildDir | Out-Null
Copy-Item -Path (Join-Path $staticDir "*") -Destination $buildDir -Recurse -Force

$escapedApiBase = $parsedApi.AbsoluteUri.TrimEnd("/").Replace("\", "\\").Replace("'", "\'")
$runtimeConfig = @"
window.KNOWLEDGEHUB_API_BASE = '$escapedApiBase';
"@ + "`n" + (Get-Content -LiteralPath (Join-Path $staticDir "runtime-config.js") -Raw)
Set-Content -LiteralPath (Join-Path $buildDir "runtime-config.js") `
  -Value $runtimeConfig -Encoding UTF8 -NoNewline

Get-ChildItem -LiteralPath $buildDir -Filter "*.html" -File | ForEach-Object {
  $content = Get-Content -LiteralPath $_.FullName -Raw -Encoding UTF8
  $content = $content.
    Replace('href="/static/', 'href="./').
    Replace('src="/static/', 'src="./').
    Replace('href="/"', 'href="./"')
  $assetVersion = Get-Date -Format "yyyyMMddHHmmss"
  $content = [regex]::Replace(
    $content,
    '\?v=[A-Za-z0-9._-]+',
    "?v=$assetVersion"
  )
  Set-Content -LiteralPath $_.FullName -Value $content -Encoding UTF8 -NoNewline
}

Copy-Item -LiteralPath (Join-Path $buildDir "index.html") `
  -Destination (Join-Path $buildDir "404.html") -Force
New-Item -ItemType File -Path (Join-Path $buildDir ".nojekyll") -Force | Out-Null

$branchExists = $false
git show-ref --verify --quiet "refs/heads/$Branch"
if ($LASTEXITCODE -eq 0) {
  $branchExists = $true
}

if ($branchExists) {
  git worktree add $worktreeDir $Branch
} else {
  git worktree add --detach $worktreeDir
  git -C $worktreeDir switch --orphan $Branch
}

git -C $worktreeDir rm -rf --ignore-unmatch . | Out-Null
Get-ChildItem -LiteralPath $worktreeDir -Force |
  Where-Object Name -ne ".git" |
  ForEach-Object {
    $target = Assert-WorkspacePath $_.FullName
    Remove-Item -LiteralPath $target -Recurse -Force
  }
Copy-Item -Path (Join-Path $buildDir "*") -Destination $worktreeDir -Recurse -Force
Copy-Item -LiteralPath (Join-Path $buildDir ".nojekyll") `
  -Destination (Join-Path $worktreeDir ".nojekyll") -Force

git -C $worktreeDir add -A
$changes = git -C $worktreeDir status --porcelain
if ($changes) {
  git -C $worktreeDir commit -m "deploy: publish GitHub Pages frontend"
  git -c http.version=HTTP/1.1 -C $worktreeDir push -u $Remote $Branch
} else {
  Write-Host "GitHub Pages branch is already current."
}

git worktree remove --force $worktreeDir
Write-Host "GitHub Pages frontend prepared with API base: $($parsedApi.AbsoluteUri.TrimEnd('/'))"
Write-Host "Expected site: https://<github-user>.github.io/<repository>/"
