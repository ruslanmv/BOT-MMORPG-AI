# G03 — FlightGear bounded wing-level recovery (reproduction)

**What is tested:** a *hybrid* recovery task, not autonomous flight. Each round a gust rolls
the Cessna 172P into a bank for 4 s; then a controller has 15 s to bring the wings back
within 10° of level. Every controller faces the **same gust** in a round.

| Controller | Ailerons | Elevator |
|---|---|---|
| **ai** (learned) | published banking model `ruslanmv/autoteach-flightgear-bank`, from the screenshot only | classical height hold |
| **classical** (reference) | P controller on the **true roll angle** (privileged simulator state) | classical height hold |
| **hands_off** (baseline) | none | classical height hold |

Fresh scenarios: three airports and times of day never used for training, testing or the
first pilot run (KSQL morning, KHWD dusk, KNUQ noon), 6 rounds each, new seeds.
Tool: `devtools/sim_games/fg_pilot.py --modes ai,hands_off,classical`. FlightGear 2020.3
(Debian `flightgear`), Cessna 172P, chase view, 3,000 ft.

## Results (18 rounds per controller)

| Airport | ai level share | hands-off | classical |
|---|---|---|---|
| KSQL | 0.64 | 0.26 | 0.78 |
| KHWD | 0.30 | 0.20 | 0.90 |
| KNUQ | 0.41 | 0.07 | 0.78 |
| **All** | **0.45** | 0.17 | 0.82 |
| Rounds that got back within 10° | **17/18** | 7/18 | 18/18 |
| Median seconds to level (rounds that did) | 6.2-7.5 | 1.2-2.5* | 4.1-5.1 |

\* hands-off only levels when the gust happened to leave the wings near level.
Per-round numbers including max altitude and heading deviation: `docs/g03-results/*.json`.

## Verdict

- **Reproduced:** the learned model levels the wings from pictures alone much more often
  than hands-off (17/18 vs 7/18 rounds; 45% vs 17% of the time level).
- **Not as good as a simple classical controller** that reads the true roll (82%, 18/18,
  faster). The picture-only model is slower and holds level less tightly (it uses only 3
  classes, so it can't do gentle corrections and sometimes overshoots).
- **Claim allowed:** "learned wing-level recovery from video, better than hands-off".
  **Not claimed:** stable flight, heading/waypoint following, take-off or landing — none was
  tested. Elevator is classical in every mode.

## Next (not done)
- Finer roll classes (or regression) to reduce overshoot; then a stable-flight task
  (hold level for 60 s under repeated gusts) as a separate, pre-declared test.

## Part 2 — steady flight through repeated gusts (pre-declared 2026-12-18, before any run)

**Task:** one continuous 60 s flight per run. Every 8 s a gust rolls the plane (ailerons ±0.5 for
2 s, direction random per gust, the same sequence for every controller in a run). Between gusts the
controller keeps the wings level. Elevator: the same classical height hold for every controller.

**Controllers:** `ai` (the published banking model, ailerons from the picture only), `hands_off`,
`classical` (P controller on the true roll, privileged reference).

**Runs:** KSQL, KHWD, KNUQ (never used for training or the fresh test) × 3 seeds each = 9 runs per
controller, run once.

**Score:** share of the 60 s with |roll| ≤ 10° (gust seconds included), plus the worst roll.

**Pass rule:** the AI's mean level share is **≥ hands-off's + 0.25** and **≥ 0.50**. The classical
controller is reported, not a bar to beat. Claim if it passes: "keeps the wings level for a minute
through repeated gusts, from the picture alone (height held by a simple rule)". No claim about
heading, navigation, take-off or landing.

### Part 2 results (2026-12-18, run once; KNUQ re-run after a container restart cut it short)

| Airport | AI level share | Hands-off | Classical (true roll) |
|---|---|---|---|
| KSQL (noon) | 0.573 | 0.053 | 0.637 |
| KHWD (morning) | 0.555 | 0.062 | 0.629 |
| KNUQ (afternoon) | 0.582 | 0.052 | 0.596 |
| **All 9 runs** | **0.570** (worst run 0.506) | 0.056 | 0.621 |
| Mean worst roll | 39° | 79° | 34° |

Level share counts the gust seconds too (2 s of every 8 s are forced banks), so no controller can
reach 1.0. **Verdict: PASS** (0.570 ≥ hands-off 0.056 + 0.25 = 0.306, and ≥ 0.50). Claim allowed:
"keeps the wings level through a minute of repeated gusts, from the picture alone (height held by a
simple rule)". It stays below the classical controller that reads the true roll. Not claimed:
heading, navigation, take-off or landing. Per-run data: `docs/g03-results/steady-*.json`.

## Game-time variant for HD filming (2026-12-21): not passed, recorded

Asked by the AI Video Studio (HD film on a CPU-only machine). Pre-declared in `devtools/play/fg_gametime.py`: sim at 0.25x,
everything timed on `sim/time/elapsed-sec`, one AI decision per 1.0 s of game time, 1280x720 window, same pass rule.
Probe (KSQL seed 1, not filmed): 0.508. Batch (`devtools/play/fg_gametime_batch.sh`): the first flight, filmed at
7.5 fps, scored **0.393** (56 control steps in 60 s of game time: FlightGear draws ~2 fps at 1280x720 on llvmpipe and
its property server answers once per drawn frame); the sandbox then restarted and stopped the batch. Verdict: this
sandbox cannot run the pilot at 1280x720 well enough to film it in HD. The published real-time result (0.570, PASS)
stays the evidence; an HD film needs the owner's PC with a GPU (devtools/windows_pc job queue).
