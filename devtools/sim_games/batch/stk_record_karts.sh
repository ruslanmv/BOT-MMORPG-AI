cd "$(git rev-parse --show-toplevel)"
P=.dev-data/sims/venv-stk/bin/python
run() {  # $1 = run name, $2 = track, $3 = seed
  timeout 900 xvfb-run -a -s "-screen 0 1024x768x24" $P devtools/sim_games/stk_run.py frames --tracks $2 --steps 1500 --every 4 --karts 8 --seed $3 --out .dev-data/sims/runs/$1 > ${OUT:-/tmp/ui-checks}/$1.log 2>&1
  echo "$1 exit=$?" >> ${OUT:-/tmp/ui-checks}/stk-karts.done
}
( for t in abyss black_forest cornfield_crossing fortmagma gran_paradiso_island hacienda scotland snowtuxpeak stk_enterprise volcano_island; do run stkk-tr-$t $t 31; done; echo TRAIN_DONE >> ${OUT:-/tmp/ui-checks}/stk-karts.done ) &
( for t in candela_city cocoa_temple snowmountain xr591 ravenbridge_mansion sandtrack; do run stkk-te-$t $t 97; done; echo TEST_DONE >> ${OUT:-/tmp/ui-checks}/stk-karts.done ) &
wait
