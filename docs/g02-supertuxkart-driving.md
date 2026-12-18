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

Verdict: student v1 does not drive; worse than straight. One bounded improvement round
(DAgger: the student drives half of each step, the teacher labels every picture) is running.
The final test is run once, with the best student by validation.
