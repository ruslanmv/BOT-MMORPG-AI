# One-time setup of the BOT-MMORPG-AI work folder on the owner's Windows PC.
# Run in PowerShell inside the cloned repo (C:\botmmo\BOT-MMORPG-AI). Installs only into .venv here
# (plus ffmpeg via winget if missing). No game is installed or started; no logins are touched.
# Untested until first run on the PC (2026-12-20).
$ErrorActionPreference = "Stop"
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw "Install Python 3.11 first (python.org, tick 'Add to PATH')." }
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -e ".[dev]"
# GPU training: CUDA build of PyTorch when an NVIDIA card is present, else CPU build
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
  .\.venv\Scripts\python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
} else {
  .\.venv\Scripts\python -m pip install torch torchvision
}
# StarCraft II replays / bots (same library as the sandbox)
.\.venv\Scripts\python -m pip install burnysc2
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { winget install --id Gyan.FFmpeg -e --accept-source-agreements --accept-package-agreements }
.\.venv\Scripts\python devtools\windows_pc\pc_check.py
Write-Host "Setup done. Now run:  claude remote-control   (keep that window open)"
