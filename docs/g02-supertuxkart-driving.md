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

## Results

(filled in after the runs; failures included)
