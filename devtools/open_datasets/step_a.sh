#!/bin/bash
# Step A of PLAN.md from start to end, one program for the night: school, 12 trainings (3 at a time), exam once. Can be started again.
#   bash devtools/open_datasets/step_a.sh <python> <walks> <minecraft pictures> <runs folder>
set -eu
P=$1 WALKS=$2 CAVE=$3 RUNS=$4
cd "$(dirname "$0")/../.."
export OMP_NUM_THREADS=1
mkdir -p "$RUNS"
[ -f "$RUNS/school.done" ] || { OMP_NUM_THREADS=3 "$P" devtools/open_datasets/school.py --data "$CAVE" --out "$RUNS/body.pt" > "$RUNS/school.log" 2>&1; touch "$RUNS/school.done"; }
one() { # kind amount seed
  local o="$RUNS/$1-$2-$3" b=()
  [ -f "$o/done" ] && return 0
  [ "$1" = schooled ] && b=(--body "$RUNS/body.pt")
  mkdir -p "$o"
  "$P" devtools/outdoor_obstacles/way_eyes.py train --data "$WALKS" --train "21001-$((21000 + $2))" --choose 21101-21120 --seed "$3" --out "$o" "${b[@]}" > "$o/log" 2>&1
  touch "$o/done"
}
export -f one; export P WALKS RUNS
for n in 20 100; do for s in 0 1 2; do for k in plain schooled; do echo "$k $n $s"; done; done; done | xargs -P 3 -L 1 bash -euc 'one "$@"' _
"$P" devtools/open_datasets/exam.py --runs "$RUNS" --data "$WALKS" --worlds 21121-21160 --out "$RUNS/exam.json"
