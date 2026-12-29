#!/bin/sh
# Practice batch: 3 games at once on their own displays. sh batch.sh <player> <out.jsonl> <level list file>
P=$1; OUT=$2; LIST=$3; i=0
for d in 91 92 93; do
  L=$(awk -v k=$i 'NR%3==k' "$LIST" | paste -sd,)
  [ -n "$L" ] && python3 devtools/supertux/play.py --player "$P" --levels "$L" --display :$d --out "$OUT" < /dev/null > /dev/null 2>&1 &
  i=$((i+1))
done
wait
