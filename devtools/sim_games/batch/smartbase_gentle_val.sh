cd /home/user/BOT-MMORPG-AI
for c in "G1 1 0.1" "G2 2 0.1" "G3 1 0.01" "G4 6 0"; do set -- $c
  timeout 7000 .venv/bin/python devtools/sim_games/base_benchmark.py --base-file .dev-data/sims/smartbase/b0-universal/backbone_features.pt --target stk_karts --target-train 'stkk-tr-abyss,stkk-tr-black_forest,stkk-tr-cornfield_crossing,stkk-tr-fortmagma,stkk-tr-gran_paradiso_island,stkk-tr-snowtuxpeak,stkk-tr-stk_enterprise' --target-test 'stkk-tr-hacienda,stkk-tr-scotland,stkk-tr-volcano_island' --fractions 1.0 0.25 --seeds 0 1 2 --epochs 6 --warm-epochs $2 --base-lr-mult $3 --out .dev-data/sims/smartbase/gentle-val-$1 > ${SCRATCH:-/tmp}/sb-val-$1.log 2>&1
  echo "$1 done: $(grep -A12 '\"summary\"' ${SCRATCH:-/tmp}/sb-val-$1.log | tr -d ' \n' | cut -c1-300)"
done
