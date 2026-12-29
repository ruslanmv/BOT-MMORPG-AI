# Pit recovery · synthetic development check

Before changing Navigator, replay two batches (generator seeds 41 and 73, 40 layouts each) with the parent version and the same inputs after the change. These generated layouts are for development only. No official game worlds, new gates or changes to the task. Record arrivals by seed and count falls. A proposed fix should improve arrivals in both batches and keep the existing tests green.

A walker starts facing a distant marker. A ledge leads into a rectangular depression deeper than 3 m with a single stepped exit. The exit may be left, right or ahead. A lake lies beyond the depression. Water is visible on the local map. Height, exact position, the exit and fall counts are referee information only. Use the existing 120 s limit and 4 m arrival radius, motion lag, limited field of view, rounded distance readings and noisy movement. Require a real walk up the ramp, no resetting after a fall.

## Failure before the change

On layout 0 of seed 41 the walker dropped seven metres, hit the far wall, reached the side of the ramp, then crossed the depression again and again. The baseline recorded 25 contacts and timed out. A cheapest-path search over a flat grid can still favor a route right up a vertical face. Smoothing a path is also unreliable when the position estimate drifts.

## Recovery

Three physical contacts in a 16 m neighborhood within 25 seconds suggest a trap. The navigator raises the path cost of those contact cells, keeps one side and searches along the boundary. It stops turning before walking so motion can be measured. Every few metres it tests a path through the wall. A failed probe helps estimate the tangent from the last two contacts. The wall axis need not match the starting camera. A sustained outward walk, water, a forward visual warning or the time bound returns control to the normal planner.

This is inference from motion. The walker has no height sensor. It can label ordinary corners as suspected pits, cannot guarantee an escape from a sealed hole and does not prevent the original fall.

## Reproduction

Run in a clean checkout of this PR, from its repository root with NumPy installed.

```sh
tmp=$(mktemp -d)
cp devtools/open_world/pit_practice.py "$tmp/"
git show 8a9c191f072510f4153c98c68f2943c761e69e73:devtools/open_world/own_map.py > "$tmp/own_map.py"
python "$tmp/pit_practice.py" > "$tmp/before"
python devtools/open_world/pit_practice.py > "$tmp/after"
paste "$tmp/before" "$tmp/after"
```

Columns are generator seed, zero-based index, exit side (−1 left, 0 ahead, 1 right), arrival, falls, detected contacts and repeated contacts. The last column is an additional diagnostic collected after the first comparison. It counts contacts within 1.5 m and 35° of any earlier one in the run, using the referee's positions and the same tolerances as `Navigator.clear`. No telemetry is passed to the player. These are development results on constructed terrain, not a game-world test.

## Results on 80 paired layouts

| Generator seed | Arrived before | Arrived after | Contacts before → after | Repeats before → after |
|---|---:|---:|---:|---:|
| 41 | 23/40 | 38/40 | 600 → 667 | 95 → 29 |
| 73 | 23/40 | 38/40 | 613 → 731 | 113 → 46 |
| Total | 46/80 | 76/80 | 1,213 → 1,398 | 208 → 75 |

[Paired counts for every layout](pit-practice.csv). 31 misses became arrivals. Seed 41 layout 17 regressed. The other three misses were 41/39, 73/19 and 73/32. All 80 runs fell once in both versions. Total contacts rose by 15.3% as the search probes different places, while repeats fell by 63.9%. This measures recovery in a narrow family of pits with a stepped exit. It tells us nothing about preventing falls or proving performance in Luanti.

During development, snapping the wall to the map axes produced 75/80 arrivals. The actual hand starts at an arbitrary yaw. Estimating the wall direction from contact pairs avoids that assumption. A trial with an earlier trigger and wider probe spacing also got 75/80, with more contacts. All three are development trials on the same layouts. The second version is the one above. A repeat replay with contact diagnostics reproduced every arrival, fall and contact count.
