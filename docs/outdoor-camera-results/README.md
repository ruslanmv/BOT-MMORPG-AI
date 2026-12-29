# Camera looks where she walks: old against new, 20 practice walks

Independent comparison by the Studio session of BOT's `feature/keep-running` at 32325d2. Pretend worlds only, not the game.

**Rule, written 2026-12-27 before any of these worlds was walked.** Areas 601-620, 120 seconds each, the same areas for both. Old: `still_camera=True`. New: as built.
Each once; a crash counts as a lost run. The new one is better if all hold:
1. it ends early because the place is lost in no more walks than the old one, and in at most 1 of 20,
2. new squares a minute: at least 90 % of the old one's, over all 20 walks,
3. the place at the end is right: at most 2 map pixels off in the middle walk and never more than 5,
4. the camera looks where she walks (within 30 degrees) at least 70 % of the walking time.

Blur, hits and enemies are not in the practice world, so this says nothing about them.

## Result: the new camera is better on all four points (2026-12-27)
| | Rule | Old | **New** |
|---|---|---|---|
| Place lost, walk ended early | not more than old, at most 1 of 20 | 2 (areas 614, 620) | **1** (area 614) |
| New squares, all walks | at least 90 % of old | 701 | **724** (103 %) |
| Place wrong by, middle / worst | at most 2 / 5 pixels | 0.8 / 3.1 | **0.9 / 1.7** |
| Camera looks where she walks | at least 70 % | 26 % | **92 %** |

Recovered on the way: 6 times each. No second in water for either.

Area 614 loses both within seconds of the start (old 11.5 s, new 2.6 s): a weak spot at the start of a run that the new camera doesn't cure. The first reading of that new
walk failed in the comparison script, not in the explorer (no line had been written yet); the script was repaired and the walk repeated, with area 605 as a control that came out
identical. Numbers per walk: `walks.json`; script: `compare.py` (it needs a checkout with `still_camera`).

Practice world only: no blur, no enemies, no hits, and the turning speed is the measured one. The next proof is one short live run on the PC.

---
# Second version (88ea148, PR #443): one whole turn, the way kept 3 s, the direction followed over time

The first version passed here and then **failed live**: 186 turns in 3 minutes and still sideways in 69 % of the looks. The practice world was too kind: the small map was never
misread, looking and turning cost nothing, the way seldom changed. So this comparison is made in the troubles seen live.

**Rule, written 2026-12-27 before any of these areas was walked.** 120 seconds each, the same areas for both, once. Still: `still_camera`. Forward: as built.
- **Hard**, areas 801-820: `slow` + `jumpy` + `mirror` of BOT's `camera_compare.py` together.
- **Calm**, areas 821-832: `slow` only.

"Sideways" is measured from outside, in the practice world itself: walking time with the camera more than 45 degrees from the way she really walks.
Forward passes if all hold:
1. sideways: hard at most 35 %, calm at most 20 %,
2. new squares: at least 90 % of the still camera's, in hard and in calm, all walks together,
3. walks ended because the place is lost: no more than with the still camera, over all 32, and at most 2,
4. a map begun again (`restarts`) in at most 3 of the 32 more than with the still camera.

## Trying to break memory.View (88ea148), made-up cases only
`break_view.py` (add `proposed` for the repair). Longest stretch with the direction more than 60 degrees wrong:

| Case, 60 seconds each | As built | Proposed |
|---|---|---|
| a bright patch that stays put, turns of 45 degrees | 34 % wrong, 2.7 s | **0** |
| the same, no straight piece walked | 45 %, 9 s | **0** |
| first reading wrong, no straight piece | 100 %, 60 s | **14 %, 8.4 s** |
| turned by hand 150 degrees, no straight piece | 83 %, 50 s | **12 %, 7.2 s** |
| the game ignores one turn, no straight piece | 85 %, 51 s | **12 %, 7.2 s** |
| the last two with straight pieces; sliding along a wall; the glare of the first live run | 0 to 4 %, up to 2.1 s | the same |

Two causes. (1) A reading within 50 degrees is believed at once, so turns of 45 degrees one after another leave the reading on a bright patch of ground. (2) The looks that say
otherwise are not turned along with the camera, so with a turn every 3 seconds they never reach 25 in a row.

### Result: the second version passes all four, now in the troubles seen live (2026-12-27)
| | Rule | Hard: still | Hard: **forward** | Calm: still | Calm: **forward** |
|---|---|---|---|---|---|
| Sideways, over 45 degrees | hard 35 %, calm 20 % at most | 65 % | **9 %** | 54 % | **3 %** |
| New squares, all walks | at least 90 % of still | 371 | **434** | 438 | **434** |
| Place lost, walk ended | no more than still, at most 2 | 2 of 20 | **0** | 1 of 12 | **0** |
| Map begun again | at most 3 more than still | 0 | **1** | 0 | **0** |

The PC saw the same live the same evening: sideways 72 % -> 15 %. Numbers: `second.json`. A first start stopped on a missing folder before any area was walked.

**Third version (ead2ca2: smooth turns, direction repair): the same rule, written before any was walked:** hard 841-860, calm 861-872.

### Result: the third version passes all four too (2026-12-27)
| | Hard: still | Hard: **forward** | Calm: still | Calm: **forward** |
|---|---|---|---|---|
| Sideways, over 45 degrees | 64 % | **8 %** | 36 % | **1.5 %** |
| New squares, all walks | 405 | **393** (97 %) | 428 | **468** |
| Place lost, walk ended | 1 of 20 | **0** | 1 of 12 | **0** |
| Map begun again | 0 | **0** | 0 | **0** |

The smooth turns (0.4 to 0.8 s each, 599 in 40 minutes) cost 3 % of the squares in the hard areas. Numbers: `third.json`.
