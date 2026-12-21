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
- Extra teacher data (seeds 180-299, 8% random moves; cut at 6,289 pictures by a sandbox restart): **student v3**
  (gate accepted): validation **935 m, 7 / 10 crashes**. Note: seeds 180-299 were used as teacher data instead of the
  second DAgger range written above; they are training seeds either way (validation and final untouched).
- **DAgger round 2** (seeds 300-339, beta 0.5, with v3): **student v4** gate accepted, validation 894 m, 8 / 10 crashes
  → v3 chosen on validation.

## Final test (seeds 1000-1019, run once with v3): **FAIL**

| Driver | Mean distance | Crashes |
|---|---|---|
| **student v3 (picture only)** | **917 m** | **14 / 20** |
| keep | 508 m | 20 / 20 |
| random | 226 m | 20 / 20 |
| teacher (privileged) | 1,397 m | 2 / 20 |

Rule 1 needed ≥ max(2 × 508, 508 + 300) = 1,016 m → 917 m fails. Rule 2 needed ≤ 12 crashes → 14 fails.
The student clearly learned something (1.8× keep's distance, 6 fewer crashes) but not enough: **not runnable, not
published as a player.** Per-episode logs: `.dev-data/sims/runs/hwd-final/`. Ideas for a new attempt (new pre-declared
test): frame stacking so the model sees speed and closing gaps, more lane-change examples, a learned speed head.
