cd "$(git rev-parse --show-toplevel)"
P=.dev-data/sims/venv-stk/bin/python
for t in abyss alien_signal black_forest cornfield_crossing fortmagma gran_paradiso_island hacienda lighthouse mines minigolf olivermath scotland snowtuxpeak stk_enterprise volcano_island zengarden; do
  while [ "$(pgrep -fc 'stk_run.py frames --tracks')" -ge 3 ]; do sleep 5; done
  ( timeout 900 xvfb-run -a -s "-screen 0 1024x768x24" $P devtools/sim_games/stk_run.py frames --tracks $t --steps 1500 --every 4 --seed 11 --out .dev-data/sims/runs/stk-tr-$t > ${OUT:-/tmp/ui-checks}/stk-tr-$t.log 2>&1; echo "$t exit=$?" >> ${OUT:-/tmp/ui-checks}/stk-tracks.done ) &
  sleep 2
done
wait; echo ALL >> ${OUT:-/tmp/ui-checks}/stk-tracks.done
