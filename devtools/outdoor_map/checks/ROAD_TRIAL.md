# Camera and road trial

## Rules before running

This is a practice comparison with fixed seeds, for deciding what to build
next. It does not authorize any live actions. Use the same 30 simulated
seconds per run, a 0.3 s picture delay, a fresh map, and the same helper
turn time on each arm. Use worlds 1461–1468. Keep the four odd worlds as
generated. In the four even worlds paint a nearby bent road to exercise
joining and following a path. Keep the original lakes and hidden rocks.

1. Reproduce the side-step in a five-second forced eastbound walk. After
   the first acknowledged turn, the next drive must be W on a clear,
   aligned route. No additional key press while waiting for a fresh frame.
   The still-camera switch and a helper that ignores turns must still work.
2. Compare the original driver at `286b497`, the corrected driver, and the
   corrected driver with early road guidance. Use simulator positions only
   for scoring. Count new cells outside the starting cell per **budgeted**
   minute, completed runs, stuck observations, water time, expired drives,
   final key release, and the fraction of movement commands other than W.
   Count actual key commands separately from estimated camera direction.
3. Keep the camera fix if the regression passes, aggregate non-W share
   falls, and it causes no additional water, expired drives or early stops.
   For road guidance to merit a larger trial require at least 5% more new
   cells versus the corrected driver, no more stalls or early stops, no
   water or expired drives and all keys released. Report all runs, including
   failures. Keep road guidance out of live defaults even if it passes.

The simulator has no real enemies, stamina, cliffs or prompts. It applies
the requested rotation at once, then charges time for it. It cannot
establish real control latency, fighting safety or reliable item pickup.

## Results on 2026-12-28

| Driver | New cells | Cells per minute | Commands other than W alone | Finished |
|---|---:|---:|---:|---:|
| Original forward camera | 79 | 19.75 | 45/667 (6.75%) | 8/8 |
| Recompute keys from the fresh heading | 77 | 19.25 | 10/667 (1.50%) | 8/8 |
| Corrected camera plus early road guidance | 76 | 19.00 | 17/661 (2.57%) | 8/8 |

**Keep the steering correction.** On the forced eastbound route the first
fresh view after turning still sent D on the original driver. With the fix
it sent W. Counts include deliberate strafing, diagonals and reversing, so
they measure the keys sent, not how often the camera was wrong. Coverage
fell by two cells. There is no evidence here of a speed improvement.

**Keep the early road preference in practice only.** It produced a bearing
on 101 replans but reached one fewer cell than the corrected camera alone.
It won on one seed, tied on five and lost on two. The next comparison needs
longer trips with dead ends, blocked returns and already explored ground.

| World | Added bend | Original cells | Corrected cells | With early roads | Road hints |
|---|---|---:|---:|---:|---:|
| 1461 | No | 9 | 9 | 9 | 0 |
| 1462 | Yes | 9 | 10 | 9 | 23 |
| 1463 | No | 8 | 9 | 9 | 19 |
| 1464 | Yes | 9 | 9 | 10 | 17 |
| 1465 | No | 12 | 9 | 9 | 3 |
| 1466 | Yes | 11 | 10 | 10 | 20 |
| 1467 | No | 12 | 12 | 12 | 0 |
| 1468 | Yes | 9 | 9 | 8 | 19 |

All 24 runs released every key, with zero expired drives, zero seconds in
water and no movement attempts with zero displacement. This short sample
did not exercise a collision. Unit tests cover a one-pixel stream, a road
across water, blocked directions and enemy exclusions.

## How to reproduce

From the repository root, use the same Python environment with NumPy and
OpenCV. Each line is a separate run. For the original driver, copy only
`road_compare.py` into the same relative folder in a checkout of
`286b497` and use the first command there. Sum cells over four budgeted
minutes per driver and divide total non-W commands by total drives.

```bash
python devtools/outdoor_map/checks/road_compare.py
python devtools/outdoor_map/checks/road_compare.py --roads
python -m pytest -q tests/test_outdoor_drive.py tests/test_outdoor_explore.py -k "camera or held_way or road"
```
