# Walk a drawn line (owner's Test 01: Mondstadt to the Thousand Winds Temple)

`route.py` turns a drawn line into the next place to walk to; `drive_explore.py --route <file>` walks it. It stops at the end of the line.
Position comes from the minimap, the camera looks where she walks, rocks she bumped into are remembered and walked around, water is never entered.

## Practice worlds (`route_walk.py`)
12 legs of 26 minimap pixels, 8 checkpoints, a sharp turn near the end; `rocks` puts up to three rocks on the line. Scored with the true place.

**Rule for the final, written before it (2026-12-28):** worlds 101–116, `rocks`, once. A world passes with all 8 true checkpoints in order,
"arrived", never more than 25 pixels from the line and no second in water. The follower passes with **15 of 16**.

| Worlds 1–8, for building | reached the end |
|---|---|
| first version, no plan around rocks | 5 of 8 in 4 minutes |
| with the plan around rocks | 8 of 8, at most 20 pixels off |

**Final, 2026-12-28: NOT PASSED, 10 of 16** (22 rocks on the lines). Four worlds stopped on a bug (a checkpoint walked past), two got lost
between rocks that were not there. These worlds are used up; they now serve for building.

**Repairs since:** a missed checkpoint is walked back to; where she has walked is free; a wall counts only when the way was held the whole
1.5 seconds (most false walls came right after turning round). No crash any more; about 8 of 10 building worlds pass, a few still get lost
between rocks. **Next final:** worlds 201–216, once, same rule, only after 23 of 24 building worlds pass (1–8 and 101–116).

## What this does not show
The practice worlds have no cliffs, no enemies, no hills and a perfect scale. Before the real walk:
1. **The points.** From the owner's own walk of the route (best: exact places, `frame: map`), or from a clean map picture plus the scale.
2. **Is it walkable?** The owner's walk answers that too. She has no working cliff detector: only a route that a person has walked is walked.
3. **Order:** the last sharp turn first, then parts, then the whole route. The owner says when.
4. **Final of the real route (owner's numbers):** 8 of 8 checkpoints, at most 15 minutes, no help, no fall, no teleport, 4 of 5 runs. The
   allowed distance from the line is set after the owner's own two walks are compared, before the first real run.

## Building check after fixing stale direction penalties

A stall marked the wall at its location **and** penalized that compass direction
for the rest of the walk. One stall cost 4.5 points in route mode. Even a turn
of 45° away from the target cost only about 1.76 points. This could overrule
the detour planner long after the wall was behind the walker. On a drawn route
the penalty now applies only to the immediate decision. The wall location and
its blocked direction remain available to both the planner and local steering.
Free exploration keeps its original scoring and memory.

In `rocks`, the three reported worlds timed out at 240 seconds on `9a854e0`.
These are true checkpoints and maximum distances from the line in minimap pixels.

| World | Before | After | Arrived in minutes |
| --- | --- | --- | --- |
| 104 | 6/8, 65.3 px | 8/8, 12.8 px | 2.82 |
| 105 | 2/8, 18.1 px | 8/8, 20.9 px | 3.10 |
| 114 | 4/8, 106.8 px | 8/8, 12.0 px | 2.63 |

**24/24 building worlds passed** with the change. All reached eight true
checkpoints in order and reported arrival, with zero seconds in water.
The largest deviation was 23.5 px in world 116. The final set remains unused
by this check. These generated lines say nothing about the scale or terrain
of the [Test 01 drawing](../routes/README.md).

Reproduce just the building runs from the repository root. The upper bound
is exclusive.

```sh
python devtools/outdoor_map/checks/route_walk.py rocks 1 9
python devtools/outdoor_map/checks/route_walk.py rocks 101 117
```
