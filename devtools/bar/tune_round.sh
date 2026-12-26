#!/usr/bin/env bash
# One BAR tuning round (docs/bar-task.md): each profile vs default BARb on a design map, sides swapped.
# Waits until no other bar_match.py runs (both engines would write the same infolog.txt).
# usage: tune_round.sh <map> <seeds> <outdir> <profile>...
set -u
map=$1; seeds=$2; out=$3; shift 3
mkdir -p "$out"
# only python processes count: the checking PowerShell's own command line contains the pattern too
while powershell -NoProfile -Command "if (Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -match 'bar_match' }) { exit 0 } else { exit 1 }"; do sleep 60; done
for p in "$@"; do
  C:/Python311/python.exe devtools/bar/bar_match.py --map "$map" --a BARb --a-profile "$p" --b BARb --seeds "$seeds" --swap \
    --speed 20 --timeout 1500 --window-pos=-3000,0 --out "$out/$p.jsonl" > "$out/$p.log" 2>&1
  echo "done $p $(date +%H:%M)"
done
# honest summary of every profile: wins with their 95% range, errors and missing games (docs/TODO.md)
for p in "$@"; do
  echo "== $p"; PYTHONPATH=src C:/Python311/python.exe -m bot_mmorpg.plugins.ai_training.honest_score "$out/$p.jsonl" || true
done
