<#
.SYNOPSIS
    Installs the built setup.exe, starts the real app and checks that it works.

.DESCRIPTION
    A valid .exe is not the same as a working app. This is what a player does:
      1. Run BOT-MMORPG-AI_<version>_x64-setup.exe (silent, own folder).
      2. Start BOT-MMORPG-AI.exe and wait until its Python backend listens.
      3. Ask the backend the questions the screens ask (/health, Premium AutoTeach,
         Teach it to play, My AIs).
      4. With the app's OWN Python: import everything a player needs, then run the
         MMORPG self-test (record -> train -> check -> play, no game, no keys sent).
      5. Close the window and check that no backend process is left behind.
      6. Uninstall.
    Used by .github/workflows/build-windows-installer.yml (job "Test Installer").

.EXAMPLE
    .\scripts\installed_app_smoke.ps1 -Installer .\BOT-MMORPG-AI_1.0.0_x64-setup.exe
#>

# IMPORTANT: keep this file ASCII-only (Windows PowerShell 5.1, see lint_ascii_powershell.py).

param(
  [Parameter(Mandatory=$true)][string]$Installer,
  [string]$InstallDir = "",
  [int]$StartTimeoutSec = 600,
  [switch]$KeepInstalled
)

$ErrorActionPreference = "Stop"
$script:failures = @()
function Say  ([string]$m) { Write-Host "[INFO] $m" }
function Ok   ([string]$m) { Write-Host "[OK]   $m" }
function Fail ([string]$m) { Write-Host "[FAIL] $m"; $script:failures += $m }

if (-not (Test-Path $Installer)) { throw "installer not found: $Installer" }
$Installer = (Resolve-Path $Installer).Path
if (-not $InstallDir) {
  # Get-Item gives the long path: runners have an 8.3 short name in TEMP (RUNNER~1)
  $InstallDir = Join-Path (Get-Item $env:TEMP).FullName "bmo-installed-app"
}
if (Test-Path $InstallDir) { throw "the install folder already exists: $InstallDir" }

# ---- 1. Install ----
Say "Installing $Installer into $InstallDir"
$p = Start-Process -FilePath $Installer -ArgumentList "/S", "/D=$InstallDir" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "silent install failed (exit $($p.ExitCode))" }
$exe = Join-Path $InstallDir "BOT-MMORPG-AI.exe"
if (-not (Test-Path $exe)) { throw "BOT-MMORPG-AI.exe is missing after the install" }
Ok ("installed, main exe {0:N1} MB" -f ((Get-Item $exe).Length / 1MB))

# ---- 2. Start the app like a player and wait for its backend ----
$app = Start-Process -FilePath $exe -PassThru
Say "app started (pid $($app.Id)); the first start unpacks the Python runtime"
$backend = $null
$port = 0
$t0 = Get-Date
while (((Get-Date) - $t0).TotalSeconds -lt $StartTimeoutSec) {
  $backend = Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
    Where-Object { $_.CommandLine -match "entry_main\.py" -and $_.CommandLine -match "--token" } |
    Select-Object -First 1
  if ($backend) {
    $conn = Get-NetTCPConnection -State Listen -OwningProcess $backend.ProcessId -ErrorAction SilentlyContinue |
      Select-Object -First 1
    if ($conn) { $port = $conn.LocalPort; break }
  }
  $app.Refresh()
  if ($app.HasExited) { Fail "the app closed by itself (exit $($app.ExitCode)) before its backend was ready"; break }
  Start-Sleep -Seconds 2
}
$waited = [int]((Get-Date) - $t0).TotalSeconds

if ($port -eq 0) {
  Fail "no backend was listening after $waited s"
} else {
  Ok "backend listening after $waited s"
  if ($conn.LocalAddress -ne "127.0.0.1") { Fail "the backend listens on $($conn.LocalAddress), it must be 127.0.0.1 only" }
  if ($backend.CommandLine -notmatch '--token\s+"?([^"\s]+)') { throw "no token on the backend command line" }
  $token = $Matches[1]
  $base = "http://127.0.0.1:$port"

  # ---- 3. The questions the screens ask ----
  function Ask([string]$path) {
    # the server socket opens a moment before the app is ready to answer: a few tries
    for ($i = 1; $i -le 10; $i++) {
      try { return Invoke-RestMethod -Uri ($base + $path) -Headers @{ "x-auth-token" = $token } -TimeoutSec 120 }
      catch { if ($i -eq 10) { Fail "GET $path : $($_.Exception.Message)"; return $null }; Start-Sleep -Seconds 3 }
    }
  }
  $h = Ask "/health"
  if ($h) {
    if ($h.ok) { Ok "/health ok" } else { Fail "/health says not ok" }
    $file = Split-Path $Installer -Leaf
    if ($h.version -and $file -like "*_$($h.version)_*") { Ok "version $($h.version), the same as the installer" }
    else { Fail "/health says version '$($h.version)' but the installer is $file" }
    if ($h.modelhub) { Ok "ModelHub is available" } else { Fail "ModelHub is not available: $($h.warning)" }
    if ($h.data_root_writable -eq $false) { Fail "the data folder is not writable: $($h.data_root)" }
  }
  $prem = Ask "/premium/status"
  if ($prem) {
    if ($prem.available) { Ok "Premium AutoTeach is available (version $($prem.version))" }
    else { Fail "Premium AutoTeach is not available: $($prem.reason)" }
  }
  $teach = Ask "/premium/play/teach/status"
  if ($teach) { Ok "Teach it to play answers (phase: $($teach.phase))" }
  $pk = Ask "/premium/play/packages"
  if ($pk) { Ok "Play packages answers" }
  # without the token the backend must refuse
  try {
    Invoke-RestMethod -Uri "$base/health" -TimeoutSec 30 | Out-Null
    Fail "the backend answered without a token"
  } catch { Ok "the backend refuses a call without a token" }

  # ---- 4. The app's own Python ----
  $py = $backend.ExecutablePath
  Say "bundled Python: $py"
  function RunPy([string[]]$pyArgs) {
    # Windows PowerShell turns every stderr line of a program into an error; with "Stop" that would end this script
    # before the line that says what is wrong.
    $old = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try { & $py @pyArgs 2>&1 | ForEach-Object { Write-Host "       $_" } } finally { $ErrorActionPreference = $old }
    return $LASTEXITCODE
  }
  foreach ($m in "torch", "torchvision", "timm", "numpy", "cv2", "PIL", "mss", "pynput.keyboard", "pynput.mouse",
                 "win32api", "win32gui", "win32ui", "fastapi", "bot_mmorpg.plugins.gameplay.api") {
    $rc = RunPy @("-c", "import $m")
    if ($rc -eq 0) { Ok "import $m" } else { Fail "the bundled Python cannot import $m" }
  }
  Say "MMORPG self-test with the bundled Python (record, train, check, play; no game, no keys sent)"
  $rc = RunPy @("-u", "-m", "bot_mmorpg.plugins.gameplay.selftest")
  if ($rc -eq 0) { Ok "MMORPG self-test passed" } else { Fail "MMORPG self-test failed (exit $rc)" }
}

# ---- 5. Close the window: nothing may stay behind ----
$app.Refresh()
if (-not $app.HasExited) {
  $asked = $app.CloseMainWindow()
  if (-not $app.WaitForExit(30000)) {
    if ($asked) { Fail "the app did not close within 30 s" } else { Say "no main window to close on this machine: stopping the app" }
    Stop-Process -Id $app.Id -Force -ErrorAction SilentlyContinue
  } else { Ok "the app closed" }
  if ($asked -and $backend) {
    Start-Sleep -Seconds 5
    if (Get-Process -Id $backend.ProcessId -ErrorAction SilentlyContinue) { Fail "the backend is still running after the app closed" }
    else { Ok "no backend process left behind" }
  }
}
if ($backend) { Stop-Process -Id $backend.ProcessId -Force -ErrorAction SilentlyContinue }

# ---- 6. Uninstall ----
if (-not $KeepInstalled) {
  $un = Join-Path $InstallDir "Uninstall.exe"
  if (Test-Path $un) {
    $u = Start-Process -FilePath $un -ArgumentList "/S" -Wait -PassThru
    Say "uninstaller exit code: $($u.ExitCode)"
  } else { Fail "Uninstall.exe is missing" }
}

Write-Host ""
if ($script:failures.Count -eq 0) { Ok "the installed app works"; exit 0 }
Write-Host "[FAIL] $($script:failures.Count) problem(s):"
foreach ($f in $script:failures) { Write-Host "  - $f" }
exit 1
