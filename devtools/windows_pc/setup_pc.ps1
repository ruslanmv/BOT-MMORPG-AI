# One-time setup of the BOT-MMORPG-AI work folder on the owner's Windows PC.
# Run in PowerShell inside the cloned repo (C:\botmmo\BOT-MMORPG-AI). Installs only into .venv here
# (plus ffmpeg via winget if missing). No game is installed or started; no logins are touched.
# Untested until first run on the PC (2026-12-20).
$ErrorActionPreference = "Stop"
if (-not (Get-Command python -ErrorAction SilentlyContinue)) { throw "Install Python 3.11 first (python.org, tick 'Add to PATH')." }
if (-not (Test-Path .venv)) { python -m venv .venv }
.\.venv\Scripts\python -m pip install --upgrade pip
# backend = FastAPI + uvicorn for the app's sidecar (first PC run: the app failed with "No module named 'uvicorn'")
.\.venv\Scripts\python -m pip install -e ".[dev,backend]"
# GPU training: `pip install -e .[dev]` above pulls the CPU build of PyTorch, so replace it with the CUDA build
# when an NVIDIA card is present (first run on the owner's PC, 2026-12-23: the cu124 index stops at torch 2.6;
# cu132 gave torch 2.16 + CUDA on an RTX 4080 Laptop).
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
  # keep numpy<2 in the same command: --force-reinstall otherwise pulls numpy 2 and breaks the app's pin;
  # the PyPI extra index supplies torch's CUDA runtime wheels (--no-deps leaves torch unable to load its DLLs)
  .\.venv\Scripts\python -m pip install --upgrade --force-reinstall torch torchvision "numpy<2" "pillow<11" --index-url https://download.pytorch.org/whl/cu132 --extra-index-url https://pypi.org/simple
  .\.venv\Scripts\python -c "import torch; assert torch.cuda.is_available(), 'CUDA torch not working'; print('CUDA ok:', torch.cuda.get_device_name(0))"
}
# StarCraft II bots: burnysc2 needs numpy>=2 while the app pins numpy<2, so it gets its own venv (as in the sandbox)
if (-not (Test-Path .dev-data\sims\venv-sc2)) { python -m venv .dev-data\sims\venv-sc2 }
.\.dev-data\sims\venv-sc2\Scripts\python -m pip install burnysc2
# After a StarCraft II update, burnysc2's ability IDs can be out of date (KeyError in UnitOrder.from_proto):
#   .dev-data\sims\venv-sc2\Scripts\python -m sc2.generate_ids   (reads Documents\StarCraft II\stableid.json)
# ffmpeg records the game window; installing it with winget accepts its agreements, so the owner runs it:
#   winget install --id Gyan.FFmpeg -e
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { Write-Host "ffmpeg is missing: run  winget install --id Gyan.FFmpeg -e  (needed to record videos)" }
.\.venv\Scripts\python devtools\windows_pc\pc_check.py
Write-Host "Setup done. Now run:  claude remote-control   (keep that window open)"
