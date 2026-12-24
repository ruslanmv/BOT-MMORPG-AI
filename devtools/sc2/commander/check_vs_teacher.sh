#!/usr/bin/env bash
# StarCraft II Commander design check (docs/sc2-commander-design.md): a trained Commander and the Skyfleet teacher play the
# same 6 games vs a built-in difficulty on the TRAINING maps (never the final maps). Resumable: games already in
# games.jsonl are skipped.
#   SC2PATH=... bash devtools/sc2/commander/check_vs_teacher.sh <model-folder> [Hard] [out-folder]
set -u
MODEL=$(readlink -f "$1"); DIFF=${2:-Hard}; OUT=$(readlink -m "${3:-.dev-data/sc2/commander/check-$(basename "$MODEL")}")
REPO=$(cd "$(dirname "$0")/../../.." && pwd); PY=${PY:-$REPO/.dev-data/sims/venv-sc2/bin/python}
mkdir -p "$OUT"
for g in "AcropolisLE Terran 3001" "ThunderbirdLE Zerg 3002" "TritonLE Protoss 3003" "AcropolisLE Zerg 3004" "ThunderbirdLE Protoss 3005" "TritonLE Terran 3006"; do
  set -- $g
  for who in model teacher; do
    tag=$([ $who = model ] && basename "$MODEL" || echo teacher)
    grep -q "\"seed\": $3, .*$tag" "$OUT/games.jsonl" 2>/dev/null && continue
    arg=$([ $who = model ] && echo "--model $MODEL" || echo "")
    (cd /tmp && "$PY" "$REPO/devtools/sc2/commander/play.py" --map "$1" --race "$2" --difficulty "$DIFF" --seed "$3" $arg --out "$OUT" 2>&1 | grep '^{"map')
  done
done
"$PY" - "$OUT/games.jsonl" <<'PY'
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
for who in sorted({("teacher" if "teacher" in r["policy"] else "model") for r in rows}):
    g = [r for r in rows if (("teacher" in r["policy"]) == (who == "teacher"))]
    print(who, sum(r["won"] for r in g), "/", len(g), "won; mean game time", round(sum(r["game_seconds"] for r in g) / len(g)))
PY
