#!/bin/bash
# The player before and after a change, in turns on the same practice arenas and seeds. Goes on after a stop.
# XON_EYES=<weights> bash devtools/xonotic_fighter/diagnose/before_after.sh <out> <python> <first seed> <pairs> [switch, default XON_QUICK]
# With another switch (e.g. XON_FOLLOW) both players get the quick answers and only that switch is 0 or 1.
export PYTHONPATH="src;." OMP_NUM_THREADS=4 BOTMMO_FIRST_THREAD=16 BOTMMO_GPU_WARM_C=68 XON_MINUTES=3 PYTHONWARNINGS=ignore
out=$1 py=$2 seed=$3 pairs=$4 switch=${5:-XON_QUICK}
[ "$switch" = XON_QUICK ] || export XON_QUICK=1
for ((i = 0; i < pairs; i++)); do
  s=$((seed + i))
  # both arenas with both sides: the side comes from the seed
  if (((i / 2) % 2)); then arena=catharsis; else arena=glowplant; fi
  if ((i % 2)); then order="1 0"; else order="0 1"; fi
  for q in $order; do
    [ -f "$out/q$q/$arena-eyes-$s-at15.json" ] && continue
    "$py" -c "import sys; sys.path.insert(0, 'devtools/windows_pc'); import gentle; w = gentle.unsafe(*gentle.power()); sys.exit(f'stopped: {w}' if w else 0)" || exit 1
    env "$switch=$q" "$py" devtools/xonotic_fighter/diagnose/from_seeing_to_hitting.py play "$out/q$q" $arena eyes $s 15 || exit 1
    echo "$(date +%T) $arena $s $switch=$q done"
  done
done
