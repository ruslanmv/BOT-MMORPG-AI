#!/usr/bin/env bash
# G03 steady flight: the frozen FlightGear bank model flies 3 seeds at 3 new airports through gusts
# (docs/g03-steady-flight.md). BUNDLE defaults to the job used for the recorded result.
cd "$(dirname "$0")/../../.." && mkdir -p "${LOGS:-.dev-data/claude/logs}"
i=0
for spec in KSQL:noon KHWD:morning KNUQ:afternoon; do
  apt=${spec%%:*}; tod=${spec##*:}; i=$((i+1))
  timeout 3600 xvfb-run -a -s "-screen 0 1280x800x24" .venv/bin/python devtools/sim_games/fg_steady.py --bundle "${BUNDLE:-.dev-data/sims/autoteach-flightgear/premium/runs/job_348035b134d1/bundle}" --airport $apt --time-of-day $tod --seeds 1,2,3 --port $((5610+i)) --out .dev-data/sims/runs/g03b-$apt > ${LOGS:-.dev-data/claude/logs}/g03b-$apt.log 2>&1
done
echo G03BDONE > ${LOGS:-.dev-data/claude/logs}/g03b.done
