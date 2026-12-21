#!/usr/bin/env bash
# Play botmmo vs examplefuncsplayer on the 8 Battlecode design maps, both sides (16 games).
# Never touches the final-test maps (docs/battlecode-task.md). Needs the Battlecode 2026 scaffold:
#   BOTMMO_BATTLECODE_DIR=/path/to/battlecode26-scaffold devtools/battlecode/run_design.sh [outdir]
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
SCAFFOLD="${BOTMMO_BATTLECODE_DIR:-$HOME/battlecode/battlecode26-scaffold}"
OUT="${1:-$REPO/.dev-data/claude/arena/battlecode-design}"
MAPS="DefaultSmall,DefaultMedium,cheesebottles,starvation,toomuchcheese,closeup,arrows,canyoudig"
mkdir -p "$OUT"
rm -rf "$SCAFFOLD/src/botmmo" && cp -r "$REPO/devtools/battlecode/botmmo" "$SCAFFOLD/src/"
cd "$SCAFFOLD"
for side in A B; do
  if [ "$side" = A ]; then a=botmmo; b=examplefuncsplayer; else a=examplefuncsplayer; b=botmmo; fi
  # `run` (not `build`): build also compiles tests, which pulls from Maven Central and hit 429s.
  timeout 2400 ./gradlew -q run -PteamA=$a -PteamB=$b -Pmaps=$MAPS > "$OUT/side-$side.log" 2>&1 || true
done
wins=$(grep -h "botmmo .* wins" "$OUT"/side-*.log | grep -vc "coin flip" || true)
flips=$(grep -h -A1 "botmmo .* wins" "$OUT"/side-*.log | grep -c "coin flip" || true)
echo "{\"games\": 16, \"botmmo_wins\": $((wins)), \"of_which_coin_flips\": $((flips)), \"logs\": \"$OUT\"}"
