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
