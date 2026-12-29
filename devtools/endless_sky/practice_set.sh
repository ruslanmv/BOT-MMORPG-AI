#!/bin/sh
# One pilot2 variant on the practice duels: sh practice_set.sh <tag> <display> <systems> <skip> k=v ...
T=$1; d=$2; N=$3; K=$4; shift 4
for R in Sparrow Scrapper Wasp Fury; do
  python3 devtools/endless_sky/duel.py --player pilot2 --rival $R --systems $N --skip $K --display :$d --set "$@" --out .dev-data/es/$T.jsonl < /dev/null > /dev/null 2>&1
done
