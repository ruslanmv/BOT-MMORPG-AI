# Screeps — first task: grow a new colony (written before any test, 2026-12-19)

Local private server only (`devtools/screeps/`, see `docs/screeps-feasibility.md`). No public
server. Script: `devtools/screeps/bench.js`.

## Setup
For each seed, one random room layout is generated (walls at every edge so rooms are sealed,
random wall and swamp patches, a controller, 2 energy sources and a spawn spot, all reachable from
the spawn). The **same layout** is copied into 3 rooms that are far apart, and 3 players start
at the same time, one per room, each with a fresh spawn (300 energy) and a level-1 controller:

| Player | Code |
|---|---|
| `idle` | does nothing |
| `naive` | the smoke-test bot: up to 4 small workers, harvest → fill spawn → upgrade controller |
| `planner` | our economy bot (roles, worker count and bodies chosen on the design seeds) |

**Score:** controller points after **1,000 ticks** = all upgrade points so far (levels already
reached count their full cost, 200 for level 1→2, 45,000 for 2→3, plus progress).

## Splits
Design seeds 1-5: used to build and tune `planner`. **Final test seeds 1001-1010, run once**,
after the planner code is frozen (its file hash is written in this doc before the test).

## Pass rule (pre-declared)
On the 10 final-test rooms: `planner` scores more than `naive` in **≥ 8 of 10** rooms AND its
mean score is **≥ 1.2 × naive's mean**. `idle` is reported (it should score 0).

## Before the final test (2026-12-19)
Design seeds 1-5 (1,000 ticks): planner 619 / 1,493 / 800 / 914 / 2,088 points, naive 0 on all 5,
idle 0. Naive's 0 was a **bug in the baseline**: a full worker with a full spawn walked toward the
controller, was then out of the spawn's reach, turned back, and never upgraded. Beating that
proves nothing, so before any final-test room was played the naive bot was fixed (harvest until
full, then fill the spawn or upgrade until empty). This makes the comparison **stricter**; the
pass rule is unchanged. The planner was not tuned on the design seeds.
- Frozen planner: `devtools/screeps/bots/planner.js`, sha256 prefix `abbe5f6e13f29d55`.
- Fixed naive: `devtools/screeps/bots/naive.js` (sha256 in the result commit).
