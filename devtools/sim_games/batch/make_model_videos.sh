#!/usr/bin/env bash
# Evidence videos (30-60 s) for every published model, from its FRESH test recording
# (levels/maps/worlds the model never trained on), using the exact published model.
# Output: .dev-data/videos/<repo-name>.mp4 (+ .gif). Upload with upload_model_videos.py.
set -u
cd "$(dirname "$0")/../../.."
PY=.venv/bin/python
OUT=.dev-data/videos
mkdir -p "$OUT"
# sim | fresh run | repo | title | fps | frames
while IFS='|' read -r sim run repo title fps frames; do
  [ -z "$sim" ] && continue
  name=${repo#ruslanmv/}
  [ -f "$OUT/$name.mp4" ] && { echo "have $name"; continue; }
  echo "== $name"
  timeout 1800 $PY devtools/sim_games/demo_video.py "$sim" "$run" "$repo" "$OUT/$name" \
    --title "$title" --fps "$fps" --frames "$frames" < /dev/null 2>&1 | tail -1
done <<'LIST'
crafter|fac-crafter-crafter-optimize-1212123504-test|ruslanmv/autoteach-crafter-facing|Crafter: what is in front of me?|6|240
vizdoom|fac-vizdoom-vizdoom-opt-1-test|ruslanmv/autoteach-vizdoom-monster|ViZDoom: where is the monster?|6|240
carracing|cr-test|ruslanmv/autoteach-carracing-road|CarRacing: which way does the road go?|8|320
nethack|fac-nethack-nethack-make-1-test|ruslanmv/autoteach-nethack-neighbours|NetHack: what is next to the hero?|4|160
kaz|fac-kaz-kaz-make-1-test|ruslanmv/autoteach-kaz-danger|Knights Archers Zombies: danger or safe?|6|240
lunar|fac-lunar-lunar-make-1-test|ruslanmv/autoteach-lunar-pad|LunarLander: where is the pad?|8|320
miniworld|fac-miniworld-miniworld-make-1-test|ruslanmv/autoteach-miniworld-box|Miniworld: where is the red box?|6|240
highway|hw-verify|ruslanmv/autoteach-highway-lanes|highway-env: which lane am I in?|6|240
supertux|stx-test|ruslanmv/autoteach-supertux-world|SuperTux: which world is this?|6|231
openttd|ottd-test|ruslanmv/autoteach-openttd-climate|OpenTTD: which climate?|4|200
luanti|mt-test|ruslanmv/autoteach-luanti-look|Luanti: what am I looking at?|5|250
endless_sky|es-test|ruslanmv/autoteach-endless-sky-screens|Endless Sky: which screen?|3|108
LIST
