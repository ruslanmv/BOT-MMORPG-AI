#!/bin/bash
# The one final test of docs/mindustry-task.md: 5 new maps x seeds 11, 12 x (idle, random, miner), 7 games at a time.
# Refuses to run when the frozen files changed or when a result file already exists.
cd "$(dirname "$0")/../.." || exit 1
OUT=docs/mindustry-results/final-v11.jsonl
[ -e "$OUT" ] && { echo "final already ran: $OUT"; exit 1; }
(cd devtools/mindustry && sha256sum -c frozen-v11.sha256) || exit 1
port=8001
for map in Ancient_Caldera Triad Fork Maze Islands; do for seed in 11 12; do for policy in miner random idle; do
  echo "$map $policy $seed $port"; port=$((port + 1))
done; done; done | xargs -P 7 -L 1 bash -c \
  'python3 devtools/mindustry/run_game.py --map "$0" --policy "$1" --seed "$2" --minutes 20 --wave-spacing 60 --port "$3" --out '"$OUT"' >/dev/null 2>&1'
echo done
