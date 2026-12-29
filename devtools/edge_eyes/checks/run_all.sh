#!/usr/bin/env bash
# Record worlds, train three nets, join them (cloud, 4 cores, about two hours). It never runs the test. Used 2026-12-28.
#   bash devtools/edge_eyes/checks/run_all.sh <pictures> <weights folder> "66001-66040,66051-66090" "66041-66050" ["66101-66112"]
# The last part is only recorded, for a later `edge_net.py test`. Worlds that are already there are kept. PYTHON=... if python is not on the path.
set -u
DATA=$1 OUT=$2 TRAIN=$3 CHOOSE=$4 TEST=${5:-}
P=${PYTHON:-python} HERE=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$DATA" "$OUT"
[ -d /dev/shm ] && export TMPDIR=/dev/shm # every world writes 20-50 MB while it runs; the disk was full once
worlds=()
for part in $(echo "$TRAIN,$CHOOSE,$TEST" | tr ',' ' '); do worlds+=($(seq "${part%-*}" "${part#*-}")); done
record() { # every third world, own screen and port
  for ((i = $1; i < ${#worlds[@]}; i += 3)); do
    "$P" "$HERE/luanti_edges.py" --seeds "${worlds[$i]}" --out "$DATA" --display ":$((86 + $1))" || echo "world ${worlds[$i]} failed"
  done
}
record 0 & record 1 & record 2 & wait
for w in "${worlds[@]}"; do [ -f "$DATA/$w/done.json" ] || { echo "world $w is missing, no training"; exit 1; }; done
all=
for s in 0 1 2; do
  OMP_NUM_THREADS=${THREADS:-4} "$P" "$HERE/edge_net.py" train --data "$DATA" --train "$TRAIN" --choose "$CHOOSE" --epochs 11 --seed $s --out "$OUT/s$s.pt" > "$OUT/train-$s.log" 2>&1 || { tail -3 "$OUT/train-$s.log"; exit 1; }
  all=$all,$OUT/s$s.pt
done
"$P" "$HERE/edge_net.py" join --weights "${all#,}" --data "$DATA" --choose "$CHOOSE" --out "$OUT/edge.pt"
