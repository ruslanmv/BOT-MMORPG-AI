#!/bin/sh
# Practice batch: 2 games at once (DISPLAYS="91 92") on their own displays. sh batch.sh <player> <out.jsonl> <level list file>
P=$1; OUT=$2; LIST=$3; i=0
for d in ${DISPLAYS:-91 92}; do
  L=$(awk -v k=$i -v n=$(echo ${DISPLAYS:-91 92} | wc -w) 'NR%n==k' "$LIST" | paste -sd,)
  [ -n "$L" ] && python3 devtools/supertux/play.py --player "$P" --levels "$L" --display :$d --out "$OUT" < /dev/null > /dev/null 2>&1 &
  i=$((i+1))
done
wait
