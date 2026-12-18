# G05 — CarRacing: driving from the picture (closed loop)

Written **before** any student was trained or the final test was run.

## Setup
- Game: Gymnasium `CarRacing-v3` (MIT), run through the G04 safe controller
  (`bot_mmorpg.plugins.gameplay`): clamped actions, watchdog, frozen-picture stop, controls
  released on exit, every step recorded with its source. Tool: `devtools/sim_games/cr_drive.py`.
- Episode: 1000 steps (20 s of game time) after the 50-step zoom-in. Score: **share of track
  tiles covered**, laps, and the share of steps with all four wheels on grass.
- Drivers: `teacher` (the recorder's track-following driver, reads the track = privileged),
  `student` (**learned steering** from the 96x84 picture; speed = a shared simple rule, so this
  is hybrid), `straight` and `random` (same speed rule; steering 0 or random every 10 steps).
- Student: 5 steering classes (hard_left, left, straight, right, hard_right) labelled by the
  teacher; teacher data with short steering pushes (recoveries), then at most two DAgger
  rounds (student drives half of the steps, the teacher labels every picture).

## Splits (track seeds)
- train: 100-139 (+ DAgger rounds on 140-179)
- validation: 200-204 (to choose between students; may be used many times)
- **final test: 300-309, run once** with the student chosen on validation.

## Validation baselines (measured before training)
| Driver | Mean track covered | Laps | Grass share |
|---|---|---|---|
| teacher | 0.79 | 0 | 0.00 |
| straight | 0.11 | 0 | 0.60 |
| random | 0.09 | 0 | 0.80 |

## Pass rule (pre-declared)
On the final test tracks the student passes only if **all** hold:
1. mean track covered ≥ straight's + 0.25, and ≥ 0.40;
2. mean grass share ≤ 0.25.
Otherwise it fails and nothing is published as a driver.
