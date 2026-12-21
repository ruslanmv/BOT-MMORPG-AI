# G02 — SuperTuxKart closed-loop driving (pre-registered plan)

Written **before** any student was trained, so the test can't be tuned to pass.
Tool: `devtools/sim_games/stk_drive.py` (pystk2 / SuperTuxKart 1.5, offline, PLAYER_CONTROL).

## Controllers

| Name | What it reads | Role |
|---|---|---|
| `straight` | nothing (full throttle, wheel centred) | simple baseline |
| `pursuit` | the track's centre line and the kart's position | classical **teacher** and reference; never shown as the learned driver |
| `student` | **only the rendered 224×126 picture** | the learned driver (AutoTeach bundle: picture → 5 steering bins; throttle fixed at full) |

Rescue (the in-game button) is pressed automatically after ~3 s stuck, for every controller, and counted.

## Data and splits (by whole track)

- **Train** (teacher data, with random steering pushes so recovery states appear; label = what the teacher would do there):
  cornfield_crossing, fortmagma, gran_paradiso_island, hacienda, snowtuxpeak, stk_enterprise, lighthouse, zengarden, olivermath, minigolf
- **Validation** (for choosing settings): scotland, volcano_island
- **Final test** (never used for driving data or tuning): candela_city, cocoa_temple, snowmountain, xr591, ravenbridge_mansion, sandtrack
- Left out: abyss, alien_signal, mines (the game crashes: no lap line); black_forest (the teacher gets stuck at one spot).

## Gate (declared before the final test)

On the 6 final-test tracks, one 1-lap episode each, same seeds for every controller, at most 3000 steps:

1. The student **finishes at least 3 of 6 laps**, and
2. its **mean best progress** is at least the `straight` baseline's **+ 0.25** (a quarter lap better on average).

The teacher's result is reported as a reference, not a target. Six episodes is a pilot, not
proof of general driving. If the student fails, it is reported as failed; the published
kart-close-ahead model stays a perception model and nothing is presented as a driver.

## Measurement fix (made on validation tracks, before any final-test run)

"Best progress" first used `distance_down_track`, then `overall_distance`. Both over-reported:
karts start just behind the line (looks like a full lap at once), and shortcuts, wrong-way
driving and rescue jumps add distance. Progress now only advances when the kart reaches the
track's segments **in order** (at most 4 segments per step). A lap counts only when the game
registers it. The gate's numbers are unchanged.

Note: the automatic rescue puts the kart back on the track facing forward, so it helps every
controller; the straight baseline benefits from it too.

## Results

### Teacher data
20/20 training laps finished by the pursuit teacher with corrective pushes (22 rescues after
pushes); 3,673 labelled pictures (straight 1,479, left 680, right 524, hard_left 498, hard_right 492).

### Student v1 (behaviour cloning on teacher data)
AutoTeach gate on held-out pictures: macro-F1 0.25 vs 0.10 baseline (accepted, but weak).

Validation tracks (seed 21, one lap each, max 3000 steps):

| Controller | scotland | volcano_island |
|---|---|---|
| pursuit (teacher, reads track state) | lap in 0 rescues, 0% off-road | lap, 0 rescues, 1% off-road |
| straight (baseline) | 0.94 progress, 4 rescues | 0.05 progress, 3 rescues |
| **student v1** (picture only) | **0.01** progress, 91% off-road | **0.09** progress, 72% off-road |

Verdict: student v1 does not drive; worse than straight.

### Student v2 (one DAgger round)
The v1 student drove half of each lap on the 10 training tracks; the teacher labelled every
picture (10/10 laps, 2,507 more pictures). Retrained on all 6,180 (advanced effort):
held-out pictures macro-F1 **0.54** (v1 0.36, guessing 0.11). Validation: scotland 0.40
progress (v1 0.01), volcano_island 0.10 (v1 0.09); still 68-80% off-road. Best by
validation, so v2 went to the final test.

### Final test — run once (6 unseen tracks, seed 77, max 3000 steps, same seeds for all)

| Track | Student v2 | Straight (baseline) | Pursuit (teacher) |
|---|---|---|---|
| candela_city | 0.10 | lap 172 s | lap 52 s |
| cocoa_temple | 0.35 | lap 224 s | lap 66 s |
| snowmountain | **lap 205 s** (5 rescues) | 0.83 | lap 65 s |
| xr591 | 0.54 (26 rescues) | 0.56 | lap 64 s |
| ravenbridge_mansion | **lap 102 s** (2 rescues) | lap 191 s | lap 86 s |
| sandtrack | 0.24 | lap 288 s | lap 57 s |
| **Laps / mean progress / rescues** | **2/6 · 0.54 · 34** | 4/6 · 0.90 · 18 | 6/6 · 1.00 · 1 |

**Gate: FAILED** (needed ≥ 3/6 laps and mean progress ≥ straight + 0.25 = 1.15, which can't be
reached because the auto-rescued straight baseline is so strong). The student did finish two
real laps by itself on unseen tracks, but it is not a driver: nothing is published, the
published kart-close-ahead model stays a perception model, and no "plays SuperTuxKart" claim
is made. Traces: `.dev-data/sims/runs/stkd-final-*/action-trace.jsonl` (not in Git).

### What to try next (not done)
- Measure **without** automatic rescue for every controller (rescue makes "drive straight" a
  strong driver and hides steering quality), as a second, separately declared gate.
- Temporal input (2-3 stacked frames) and a larger/pretrained encoder; more DAgger rounds.
- Speed control (the student always floors it; the teacher's laps are 1.5-4x faster).

## G02b — retry with the CarRacing lessons (written before any G02b training)

Changes from the first attempt (owner order 2026-12-18; the first result above stands as written):
1. **One shared speed rule** for every driver, teacher included (`--speed-target 15` m/s: throttle
   below 15, brake above 19). Only steering is learned, as in G05 CarRacing.
2. **No automatic rescue** (`--no-rescue`): a run with no new in-order progress for 150 steps
   (15 s) ends as "stuck". The rescue made "drive straight" look strong in the first test.
3. The student is warmed up at load (a slow first decision is not a driving error).

Validation probe (seed 5, before training): teacher finishes scotland in 85.9 s and
volcano_island in 138.6 s; straight gets stuck at 0.03 and 0.05 of the track.

Splits as before: train = the 10 train tracks, validation = scotland + volcano_island, final test =
candela_city, cocoa_temple, snowmountain, xr591, ravenbridge_mansion, sandtrack (seed 77, max 3000
steps), **run once** with the student chosen on validation.

**Pass rule (pre-declared):** the student finishes **≥ 3 of 6** test laps AND its mean progress is
**≥ straight's + 0.25**, both with the shared speed rule and no rescue. Otherwise it fails and nothing
is published as a driver.

### G02b results (2026-12-18)

- Teacher data with the shared speed rule: 20/20 laps on the 10 train tracks, 4,542 pictures (+3,673
  from the first attempt). Student v1: AutoTeach gate passed (held-out macro-F1 0.570 vs 0.081
  guessing, previous accepted 0.557).
- Validation (no rescue): v1 got stuck at 0.02 (scotland) and 0.01 (volcano_island). The trace shows
  full right lock during the countdown (frames before step 40 were never in training), so the kart
  veered off at the start.
- One DAgger round (student drives half, frames from step 5, 20/20 laps, 5,133 pictures). Student v2:
  **rejected by the AutoTeach gate** (0.646 vs v1's 0.661 on the same held-out pictures); v1 stayed the
  accepted student. Frame-level macro-F1 does not measure driving; the gate was not loosened.

**Final test, run once** (6 held-out tracks, seed 77, speed rule, no rescue):

| Track | Student v1 | Straight |
|---|---|---|
| candela_city | 0.124 stuck | 0.168 stuck |
| cocoa_temple | 0.055 stuck | 0.033 stuck |
| snowmountain | 0.220 stuck | 0.120 stuck |
| xr591 | 0.077 stuck | 0.193 stuck |
| ravenbridge_mansion | 0.047 stuck | 0.350 stuck |
| sandtrack | 0.030 stuck | 0.269 stuck |
| **Laps / mean** | **0/6 · 0.092** | 0/6 · 0.189 |

**Verdict: FAIL** (needed ≥ 3/6 laps and ≥ straight + 0.25). Nothing published.

What it teaches (not done): (1) a driving gate should be a short closed-loop drive, not frame-F1
(an AutoTeach change needs the owner); (2) the student needs the start phase and off-road recovery
in its data from the first round; (3) a single frame at 224x126 may be too little; try 2-3 stacked
frames or a pretrained encoder. CarRacing (G05) passed because its view is simple and top-down.
