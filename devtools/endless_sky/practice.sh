#!/bin/sh
# Practice comparison: each player on the same practice duels, one game per player at a time.
# sh practice.sh <tag> <systems> <skip> <player...>
T=$1; N=$2; K=$3; shift 3; d=${D0:-81}
for P in "$@"; do
  ( for R in Sparrow Scrapper Wasp Fury; do
      python3 devtools/endless_sky/duel.py --player $P --rival $R --systems $N --skip $K --display :$d --out .dev-data/es/$T-$P.jsonl < /dev/null > /dev/null 2>&1
    done ) &
  d=$((d+1))
done
wait
