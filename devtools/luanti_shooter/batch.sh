#!/usr/bin/env bash
# Play many games, a few side by side. batch.sh JOBS OUT "map:seeds map:seeds ..." [more options for play.py]
set -u
here=$(dirname "$0"); jobs=$1; out=$2; list=$3; shift 3
i=0
for x in $list; do
  while [ "$(jobs -rp | wc -l)" -ge "$jobs" ]; do wait -n; done
  "${PY:-.venv/bin/python}" "$here/play.py" --map "${x%%:*}" --seeds "${x##*:}" --out "$out" --display ":$((130 + i))" --port $((31400 + i)) "$@" >> "$out.log" 2>&1 &
  i=$((i + 1))
done
wait
