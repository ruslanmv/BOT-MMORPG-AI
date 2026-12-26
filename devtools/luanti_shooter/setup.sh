#!/usr/bin/env bash
# Put the newest Luanti and the free game "Block Assault" into .dev-data/luanti-shooter (dev only; nothing is installed on the system,
# nothing is bundled). Needs: Ubuntu 24.04, curl, dpkg-deb, unzip, Xvfb, python-xlib + mss in the project's .venv.
set -euo pipefail
cd "$(dirname "$0")/../.."
D=${SHOOTER_HOME:-.dev-data/luanti-shooter}
mkdir -p "$D/luanti" "$D/games" "$D/dl"
PPA=https://ppa.launchpadcontent.net/minetestdevs/stable/ubuntu   # the Luanti project's own packages
DEB=pool/main/m/minetest/minetest_5.18.1-ppa0~ubuntu24.04.1_amd64.deb
SUM=2efd9f6e53db518324eebea8cbec9fdf09c0967ecc6029f12789cc407db00179
if [ ! -x "$D/luanti/root/usr/bin/luanti" ]; then
  curl -fsSL -o "$D/dl/luanti.deb" "$PPA/$DEB"
  echo "$SUM  $D/dl/luanti.deb" | sha256sum -c -
  dpkg-deb -x "$D/dl/luanti.deb" "$D/luanti/root"
fi
if [ ! -d "$D/games/block_assault" ]; then   # game LGPL-2.1, guns CC BY-SA 4.0
  curl -fsSL -o "$D/dl/block_assault.zip" https://content.luanti.org/packages/KareaGhandTrail/block_assault/releases/28330/download/
  mkdir -p "$D/dl/ba" && unzip -q -o "$D/dl/block_assault.zip" -d "$D/dl/ba"
  mv "$D/dl/ba/block_assault" "$D/games/block_assault"
  M="$D/games/block_assault/mods"
  # the newest Luanti loads mods in another order: say what these two need
  printf 'optional_depends = bs_core\n' >> "$M/apis/hudbars/mod.conf"
  sed -i 's/^name *= *dropondie *$/&\noptional_depends = bs_core/' "$M/$(cd "$M" && grep -rlE '^name *= *dropondie' --include=mod.conf . | head -1)"
  # one computer teammate has the same name as an AI company's product: another name, so that nobody mixes it up with our AI
  sed -i 's/name = "Claude"/name = "Leo"/' "$M/engine/bs_bots/init.lua"
  # a text size without its second number stops the newest Luanti
  sed -i 's/size = {x = 2},/size = {x = 2, y = 2},/' "$M/engine/bs_core/huds.lua"
fi
"$D/luanti/root/usr/bin/luanti" --version | head -1
echo "ready: $D"
