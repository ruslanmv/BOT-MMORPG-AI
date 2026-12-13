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
  highway) pkgs=("highway-env") ; needs_x=1 ; venv="$repo/.dev-data/sims/venv-metadrive" ;;
  carracing) pkgs=("gymnasium" "box2d") ; needs_x=0 ; venv="$repo/.dev-data/sims/venv-metadrive" ;;
  crafter) pkgs=("crafter") ; needs_x=0 ; venv="$repo/.dev-data/sims/venv-metadrive" ;;
  lunar) pkgs=("gymnasium" "box2d") ; needs_x=0 ; venv="$repo/.dev-data/sims/venv-metadrive" ;;
  miniworld) pkgs=("miniworld") ; needs_x=1 ; venv="$repo/.dev-data/sims/venv-metadrive" ;;  # also needs libglu1-mesa
  kaz) pkgs=("pettingzoo[butterfly]") ; needs_x=0 ; venv="$repo/.dev-data/sims/venv-metadrive" ;;
  stk) pkgs=("pystk2-gymnasium" "pillow") ; needs_x=1 ;;  # SuperTuxKart 1.5; game data downloaded by pystk2
  flightgear)
    # System package (Ubuntu/Debian) with the San Francisco Bay area scenery. Never bundled here.
    if command -v fgfs >/dev/null 2>&1 || [ -x /usr/games/fgfs ]; then echo "ready: flightgear"; exit 0; fi
    sudo_cmd=""; [ "$(id -u)" = 0 ] || sudo_cmd="sudo"
    $sudo_cmd apt-get install -y --no-install-recommends flightgear dbus xvfb
    echo "ready: flightgear"; exit 0 ;;
  widelands)
    if command -v widelands >/dev/null 2>&1 || [ -x /usr/games/widelands ]; then echo "ready: widelands"; exit 0; fi
    sudo_cmd=""; [ "$(id -u)" = 0 ] || sudo_cmd="sudo"
    $sudo_cmd apt-get install -y --no-install-recommends widelands xdotool imagemagick xvfb
    echo "ready: widelands"; exit 0 ;;
  endless_sky)
    if command -v endless-sky >/dev/null 2>&1 || [ -x /usr/games/endless-sky ]; then echo "ready: endless_sky"; exit 0; fi
    sudo_cmd=""; [ "$(id -u)" = 0 ] || sudo_cmd="sudo"
    $sudo_cmd apt-get install -y --no-install-recommends endless-sky xdotool imagemagick xvfb
    echo "ready: endless_sky"; exit 0 ;;
  openttd)
    if command -v openttd >/dev/null 2>&1 || [ -x /usr/games/openttd ]; then echo "ready: openttd"; exit 0; fi
    sudo_cmd=""; [ "$(id -u)" = 0 ] || sudo_cmd="sudo"
    $sudo_cmd apt-get install -y --no-install-recommends openttd openttd-opengfx xdotool imagemagick xvfb
    echo "ready: openttd"; exit 0 ;;
  wesnoth)
    if command -v wesnoth >/dev/null 2>&1 || [ -x /usr/games/wesnoth ]; then echo "ready: wesnoth"; exit 0; fi
    sudo_cmd=""; [ "$(id -u)" = 0 ] || sudo_cmd="sudo"
    $sudo_cmd apt-get install -y --no-install-recommends wesnoth imagemagick xvfb
    echo "ready: wesnoth"; exit 0 ;;
  supertux)
    if command -v supertux2 >/dev/null 2>&1 || [ -x /usr/games/supertux2 ]; then echo "ready: supertux"; exit 0; fi
    sudo_cmd=""; [ "$(id -u)" = 0 ] || sudo_cmd="sudo"
    $sudo_cmd apt-get install -y --no-install-recommends supertux xdotool imagemagick xvfb
    echo "ready: supertux"; exit 0 ;;
  luanti)
    # Luanti (formerly Minetest) + Minetest Game + the Ethereal biomes mod, from the distribution.
    if command -v minetest >/dev/null 2>&1 || [ -x /usr/games/minetest ]; then echo "ready: luanti"; exit 0; fi
    sudo_cmd=""; [ "$(id -u)" = 0 ] || sudo_cmd="sudo"
    $sudo_cmd apt-get install -y --no-install-recommends minetest minetest-data minetest-mod-ethereal xdotool imagemagick xvfb
    echo "ready: luanti"; exit 0 ;;
  vizdoom) pkgs=("vizdoom") ; needs_x=0 ; venv="$repo/.dev-data/sims/venv-metadrive" ;;  # ships Freedoom
  flare)
    # System packages (Ubuntu/Debian). Flare is installed from the distribution, never bundled here.
    if command -v flare >/dev/null 2>&1 || [ -x /usr/games/flare ]; then echo "ready: flare"; exit 0; fi
    sudo_cmd=""; [ "$(id -u)" = 0 ] || sudo_cmd="sudo"
    $sudo_cmd apt-get install -y flare-game xdotool imagemagick xvfb
    echo "ready: flare"; exit 0 ;;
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
