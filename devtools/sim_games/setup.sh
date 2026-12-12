#!/usr/bin/env bash
# Install a development-only test simulator into .dev-data/sims/venv-<id>.
# Usage: devtools/sim_games/setup.sh metadrive
# Nothing here is shipped to clients. Re-running is safe.
set -euo pipefail
id="${1:-}"
repo="$(cd "$(dirname "$0")/../.." && pwd)"
venv="$repo/.dev-data/sims/venv-$id"
case "$id" in
  metadrive) pkgs=("metadrive-simulator==0.4.3") ; needs_x=1 ;;
  *) echo "unknown simulator '$id' (see devtools/sim_games/catalog.json)" >&2; exit 2 ;;
esac
mkdir -p "$repo/.dev-data/sims"
if command -v uv >/dev/null 2>&1; then
  [ -x "$venv/bin/python" ] || uv venv -q -p 3.11 "$venv"
  uv pip install -q --python "$venv/bin/python" "${pkgs[@]}"
else
  [ -x "$venv/bin/python" ] || python3 -m venv "$venv"
  "$venv/bin/pip" install -q "${pkgs[@]}"
fi
if [ "${needs_x:-0}" = 1 ] && ! command -v xvfb-run >/dev/null 2>&1; then
  echo "note: install a virtual screen for headless runs: sudo apt-get install -y xvfb libgl1-mesa-dri" >&2
fi
echo "ready: $venv"
