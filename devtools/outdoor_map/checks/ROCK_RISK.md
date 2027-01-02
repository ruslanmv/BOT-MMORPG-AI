# Offline rock and edge experiment

## Rules set before running

Use the rectangular wall and hole practice generator from
`feature/walk-with-map` at e3e5471d, scaled onto an eight-pixel minimap
grid. Positions come from the simulated minimap. Keep the physics code
and its data out of the game controller. Use only a new practice seed
namespace, `rock-risk-practice-v1`, with 0–11 for development and
100–159 for a single frozen comparison. These are not reserved worlds.
Do not discard failures or reroll maps.

Compare the existing `detect.Blocked` memory, then A (cell evidence)
and A+B (evidence and expected travel cost). Give each variant the same
map, local sensor answers and time budget. Use a common grid search and
motion checker so that the comparison changes only memory and scoring.
Run perfect sensing first. Then simulate errors measured by the existing
walked.py procedure, grouped by the saved area from 23 walks after
explore-1228130000. Use a one-count prior on each outcome, pooled rates
for an absent class, and report denominators. These are predictions of
stalls. Using those rates for edge cues is a simulation assumption.
Also report a 30% false-alarm stress case. Keep repeated views from
the same place identical. No ground truth for planning.

Each arm must complete all 60 maps. With perfect sensing require no
falls and at least 54 arrivals for A+B. With measured noise require
at least six more arrivals than Blocked, no more falls or repeated
failed moves and at least 90% of its new squares per minute. B must
match or improve A on both arrivals and falls. Report every metric
even on failure. Stress results are descriptive. No tuning on this set.

For unit checks cover duplicate views, area separation, real collisions
and walked ground, reloading the same map, diagonal corners, a failed
direction, and braking before turning beside an edge. Check that the
recorded counts reproduce the pooled forward and side figures before
using them.

## Frozen comparison

SHA-256 `c1576a9985418af8735b5d48f932d110bf148bd86b67c1852b5166686e99ea84`
over `detect.py`, `rock_risk.py` and `checks/rock_risk_compare.py` in
that order from `devtools/outdoor_map`, concatenated with CRLF normalized
to LF. Development stopped after the 12 practice maps. On those maps A+B
with measured noise reached 12 goals with zero falls and six wall contacts.
A first version tried to walk into visible walls when a detour took longer
than a bump. Two agreeing warnings and at least 95% confidence now rule
out that shortcut. Waiting for all conflicting edge reports to clear
stalled the stress trial (one arrival), so this rule was discarded.

The final design estimates prior wall and hole coverage at 12% and 6%
from the size of the rectangles. Charge four seconds per eight pixels,
ten seconds per bump and the full 360-second attempt for a fall in the
planner. In the simulator a fall ends the attempt immediately. The turn
rate is 450 degrees/s with an extra half second stationary before turning
by an edge. These are assumptions. Timeouts and holds count as misses.

**After the comparison (2027-01-01):** a bump on a diagonal step no longer
marks the target cell as a wall, because either corner cell can cause it.
The direction is still remembered. The frozen numbers and the hash above
belong to the version before this fix. The comparison was not run again.

Run `python devtools/outdoor_map/checks/rock_risk_compare.py --comparison --workers 4`.
Omit `--comparison` for development only.

## What changed

    minimap position + local warnings
                  ↓
    Blocked directions + cell probabilities (A)
                  ↓
    route cost in seconds (B) → first step → observe again

Each cell starts with prior odds p/(1−p). Multiply by hit rate divided
by false-alarm rate for a warning, or the ratio of their complements for
a clear reading. Accumulate in log space. Each observation cell contributes
once per channel. Contact overrides visual evidence. Walking onto a cell
clears it. A saved map can be reloaded for the same area and grid, with
fresh calibration. It requires the same coordinate origin.

All three use eight-way A* and the original directional `Blocked` checks.
The baseline prices only current warnings. A uses binary costs at 50%
confidence. B adds 10 × P(wall) + 360 × P(edge) seconds to travel time.
Avoid a diagonal if either side is doubtful. Return a brake instruction
for a turn next to an edge. Search stops after 4,096 discovered cells.
This tests the memory and scoring in a shared planner, not the complete
live explorer. A fresh memory is used on every terrain.

## Results on 60 fresh practice maps per row

| Sensor | Memory | Arrivals | Falls | Bumps | Repeats | Brakes | New squares/min |
|---|---|---:|---:|---:|---:|---:|---:|
| Perfect | Blocked | 38 | 0 | 1 | 0 | 398 | 9.202 |
| Perfect | A | 59 | 0 | 0 | 0 | 126 | 14.064 |
| Perfect | A+B | 59 | 0 | 0 | 0 | 88 | 14.000 |
| Measured errors | Blocked | 18 | 6 | 24 | 0 | 1558 | 5.713 |
| Measured errors | A | 41 | 17 | 24 | 0 | 375 | 13.388 |
| Measured errors | A+B | 47 | 4 | 53 | 0 | 673 | 12.769 |
| Stress | Blocked | 0 | 0 | 5 | 0 | 4128 | 1.300 |
| Stress | A | 13 | 44 | 88 | 0 | 566 | 12.236 |
| Stress | A+B | 19 | 20 | 164 | 0 | 1863 | 10.544 |

**Passed the predeclared practice rule.** A+B gained 29 arrivals over
Blocked under measured errors. It also hit more walls. Exact repeats
of a failed directed move were already zero for Blocked. That measure
misses approaches to the same rock from another angle and loops without
contact. Rate = summed unique non-start squares divided by total elapsed
minutes. The missing outcomes in each row are timeouts or holds.

Adding B to A prevented 13 falls in aggregate under measured errors,
at a cost of 29 extra bumps. Under stress (85% detection, 30% false
alarms), A+B still fell 20 times and missed 41 goals. Do not infer
safe autonomous play. Investigate approach angles and edge sensing next.

## Inputs and limitations

The existing `walked.moments` filter and `Advice` model (SHA-256 prefix
`2e3e3971`) yielded 3,923 decisions. Straight ahead, 134/147 stalls
and 212/3,380 successful moves were flagged. At the sides, 22/26
and 38/370 were flagged. The runner contains totals by anonymous area
and cycles the nine profiles by seed. The zero-stall area borrows the
pooled detection rate. The estimator uses (count + 1)/(total + 2).

Only the error rates come from recorded walks. Each simulated view
reports two independent channels for the 24 surrounding cells of a
5×5 square. The same pose yields the same answers across all arms.
Perfect answers use finite likelihoods of 0.999 and 0.001. Actual camera
views cover fewer directions, errors can correlate, and stalls can
have other causes. There are no measured cliff labels here. This
comparison cannot establish how a different route would have gone in game.
