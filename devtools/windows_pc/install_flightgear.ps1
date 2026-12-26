# install_flightgear job: FlightGear's official Windows installer + its base data, on E: (owner's OK first).
#   powershell -ExecutionPolicy Bypass -File devtools\windows_pc\install_flightgear.ps1 [-Version 2024.1.8] [-Dir "E:\FlightGear 2024.1"]
# First run on the owner's PC (2026-12-23): flightgear.org/download offers only 2024.1.x for Windows (no 2020.3);
# the 84 MB installer has NO base data (fgfs then shows "data files setup required"), so the official
# FlightGear-<ver>-data.zip (2 GB, one top folder fgdata_<x>) is unpacked to <Dir>\data. The installer is not
# Authenticode-signed (VersionInfo: The FlightGear Team). Prints a JSON result for jobs.py done-file.
param([string]$Version = "2024.1.8", [string]$Dir = "E:\FlightGear 2024.1", [string]$Download = "E:\fg-download")
$ErrorActionPreference = "Stop"
$series = ($Version -split '\.')[0..1] -join '.'
$base = "https://download.flightgear.org/release-$series"
New-Item -ItemType Directory -Force $Download | Out-Null
$exe = Join-Path $Download "flightgear-$Version-windows-amd64.exe"
$zip = Join-Path $Download "FlightGear-$Version-data.zip"
if (-not (Test-Path $exe)) { curl.exe -sSL -o $exe "$base/flightgear-$Version-windows-amd64.exe" }
if (-not (Test-Path "$Dir\bin\fgfs.exe")) {
  $p = Start-Process $exe -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', "/DIR=`"$Dir`"" -Wait -PassThru
  if ($p.ExitCode -ne 0) { throw "installer exit $($p.ExitCode)" }
}
if (-not (Test-Path "$Dir\data\version")) {
  if (-not (Test-Path $zip)) { curl.exe -sSL -o $zip "$base/FlightGear-$Version-data.zip" }
  # unpack with Python's zipfile (checks for unsafe paths; Expand-Archive is very slow on 26k files)
  python -I -c "import zipfile,sys,os;z=zipfile.ZipFile(sys.argv[1]);n=z.namelist();assert not [x for x in n if x.startswith('/') or '..' in x.split('/')];top={x.split('/')[0] for x in n};assert len(top)==1,top;z.extractall(sys.argv[2]);os.rename(os.path.join(sys.argv[2],top.pop()),os.path.join(sys.argv[2],'data'))" $zip $Dir
}
# fgfs --version can open a GUI dialog when data is missing: run it with a time limit
$o = Join-Path $Download "fgfs-version.txt"
$p = Start-Process "$Dir\bin\fgfs.exe" -ArgumentList "--fg-root=`"$Dir\data`"", '--version' -RedirectStandardOutput $o -RedirectStandardError "$o.err" -PassThru -NoNewWindow
if (-not $p.WaitForExit(45000)) { Stop-Process -Id $p.Id; throw "fgfs --version did not exit (data missing?)" }
$ver = (Get-Content $o | Select-String '^FlightGear version').ToString()
[ordered]@{
  ran = "official installer + data zip from $base"; version = $ver; fgfs = "$Dir\bin\fgfs.exe"; fg_root = "$Dir\data"
  installer_sha256 = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
  signed = (Get-AuthenticodeSignature $exe).Status.ToString()
} | ConvertTo-Json
