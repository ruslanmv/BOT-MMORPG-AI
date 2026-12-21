# highway-env: can a model drive in traffic from the picture alone? (tier B runnable, pre-declared 2026-12-21)

**Game:** [highway-env](https://github.com/Farama-Foundation/HighwayEnv) (Gymnasium, MIT), 4 lanes, 30 cars, 60 s per
episode, 2 decisions per second: lane left / keep / lane right / faster / slower. 🟢 eligible; simple top-down look → 🧪
test world. Tool: `devtools/sim_games/hw_drive.py`.

**Drivers:** `teacher` reads the true traffic (privileged, not shipped); `student` chooses the move from the 600x150
top-down picture only (learned end to end); `keep` always keeps its lane; `random`.

**Score:** metres driven before a crash or the end of the 60 s, and crashes.

## Splits (episode seeds)
Train 100-139 (+ at most two DAgger rounds on 140-179 and 180-219), validation 500-509 (choosing the student),
**final test 1000-1019, run once** with the chosen student.

## Validation baselines (measured before any training, seeds 500-509)

| Driver | Mean distance | Crashes |
|---|---|---|
| teacher | 1,321 m | 2 / 10 |
| keep | 395 m | 10 / 10 |
| random | 187 m | 10 / 10 |

## Pass rule (pre-declared)
On the 20 final episodes the student passes only if **both** hold:
1. mean distance ≥ max(2 × keep's, keep's + 300 m);
2. crashes ≤ 12 / 20.
Otherwise it fails and is not published as a player.

## Training log (validation only; final test not used)
- **Student v1** (teacher data, seeds 100-139: 3,878 pictures; lane changes rare: 119 left / 84 right): AutoTeach gate
  accepted (held-out macro-F1 0.58). Validation: **505 m, 9 / 10 crashes** (keep 395 m) — far from the bar.
- **DAgger round 1** (seeds 140-179, beta 0.5, 2,301 more pictures): student v2 **rejected by the gate** (0.597 vs v1's
  0.654 on the same held-out pictures); v1 stays accepted. The gate is not loosened.
- Next: more teacher data (seeds 180-299, 8% random moves so recoveries are seen), then retrain in the same lineage and
  re-check on validation. If it still cannot clear the bar, stop and record a FAIL (the final test stays unused).
