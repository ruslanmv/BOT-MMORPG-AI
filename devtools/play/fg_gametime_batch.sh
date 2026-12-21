#!/usr/bin/env bash
# FlightGear pilot, game-time variant: the 9 flights (3 airports x seeds 1-3) for ai and hands_off, one at a time,
# on Xvfb :95 at 1280x720. KSQL seed 1 is also filmed (7.5 fps of wall time = 30 fps of game time).
cd "$(dirname "$0")/../.." || exit 1
B=${BUNDLE:-.dev-data/sims/autoteach-flightgear/premium/runs/job_348035b134d1/bundle}
pgrep -f "Xvfb :95" >/dev/null || (Xvfb :95 -screen 0 1280x720x24 >/dev/null 2>&1 &)
sleep 1
for spec in KSQL:noon:1 KHWD:morning:0 KNUQ:afternoon:0; do
  IFS=: read -r apt tod vid <<<"$spec"
  DISPLAY=:95 timeout 3000 .venv/bin/python devtools/play/fg_gametime.py --bundle "$B" --airport "$apt" --time-of-day "$tod" \
    --seeds 1,2,3 --modes ai,hands_off --video-seed "$vid" --out ".dev-data/play/fg-gametime/$apt" \
    > ".dev-data/play/fg-gametime/$apt.log" 2>&1
done
echo DONE > .dev-data/play/fg-gametime/batch.done
