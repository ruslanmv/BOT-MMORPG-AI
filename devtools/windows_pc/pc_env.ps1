# Worker environment for one PowerShell command on the owner's Windows PC. Dot-source it first:
#   . .\devtools\windows_pc\pc_env.ps1; .\.venv\Scripts\python devtools\windows_pc\jobs.py next windows-pc
# Why (first run, 2026-12-23): user variables and PATH entries set after Claude Code started (HF_TOKEN, winget's
# ffmpeg) are not in the session's environment, and every tool call starts a fresh shell. Never echoes secrets.
$env:HF_TOKEN = if ($env:HF_TOKEN) { $env:HF_TOKEN } else { [Environment]::GetEnvironmentVariable('HF_TOKEN', 'User') }
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'   # Windows without Developer Mode: HF cache works without symlinks
$env:Path = [Environment]::GetEnvironmentVariable('Path', 'User') + ';' + [Environment]::GetEnvironmentVariable('Path', 'Machine')
if (-not $env:SC2PATH) {
  $sc2 = @("${env:ProgramFiles(x86)}\StarCraft II", "E:\StarCraft II", "D:\StarCraft II") | Where-Object { Test-Path "$_\Versions" } | Select-Object -First 1
  if ($sc2) { $env:SC2PATH = $sc2 }
}
if (-not $env:FG_ROOT) {
  $fg = Get-ChildItem 'E:\FlightGear*', "$env:ProgramFiles\FlightGear*" -Directory -ErrorAction SilentlyContinue |
    Where-Object { Test-Path "$($_.FullName)\data\version" } | Select-Object -First 1
  if ($fg) { $env:FG_ROOT = "$($fg.FullName)\data"; $env:FG_BIN = "$($fg.FullName)\bin\fgfs.exe" }
}
Write-Host ("pc_env: HF_TOKEN " + $(if ($env:HF_TOKEN) { 'set' } else { 'MISSING' }) + "; SC2PATH=$env:SC2PATH; FG_ROOT=$env:FG_ROOT; ffmpeg " + $(if (Get-Command ffmpeg -ErrorAction SilentlyContinue) { 'ok' } else { 'missing' }))
