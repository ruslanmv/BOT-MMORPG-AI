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

## Result (2026-12-19): FAIL
Final test seeds 1001-1010, run once, 1,000 ticks (planner `abbe5f6e…`, fixed naive `5baedbcc…`):

| Seed | naive | planner |
|---|---|---|
| 1001 | 1,768 | **2,213** |
| 1002 | **1,387** | 660 |
| 1003 | 1,597 | **2,074** |
| 1004 | **1,085** | 605 |
| 1005 | **1,259** | 651 |
| 1006 | **1,200** | 990 |
| 1007 | **1,190** | 600 |
| 1008 | 1,597 | **2,433** |
| 1009 | **921** | 490 |
| 1010 | **1,210** | 842 |

Planner beat naive in **3 of 10** rooms (rule: ≥ 8); mean 1,156 vs 1,321 (rule: ≥ 1.2 ×).
**FAIL.** idle scored 0 everywhere. Likely cause: the planner builds 8 workers of 300 energy
each and spends most of the 1,000 ticks refilling the spawn, while naive's 4 cheap workers start
upgrading much sooner; the planner only wins where its bigger economy pays off before the end.
Next try (new rule first): stop spawning earlier (target by source capacity), send energy to
the controller first once 4 workers exist, and test over a longer horizon too. Data:
`docs/screeps-results/`.

## Retry v2 (owner asked, 2026-12-19) — written before any v2 test
Same setup, same score (controller points after 1,000 ticks), same pass rule (planner beats
naive in ≥ 8 of 10 rooms AND mean ≥ 1.2 × naive), same fixed naive bot (`5baedbcc…`).
- Planner v2 changes: start with 2 cheap workers; then 2-WORK workers up to what the sources can
  feed (5 workers ≈ 10 WORK parts); once 4 workers exist, energy goes to the controller first and
  the spawn is refilled only when another worker is really needed.
- Design/tuning seeds: 1-5 and the used-up v1 test seeds 1001-1010.
- **New final test seeds: 2001-2010, run once** after the v2 planner is frozen (hash written
  here before the test).

### v2 tuning results (tuning seeds 1001-1005 only; final seeds 2001-2010 not played)
| Seed | naive | v2 (5 workers) | v2b (6 workers) | v3 (static miners) |
|---|---|---|---|---|
| 1001 | 1,771 | 2,422 | 2,334 | 2,038 |
| 1002 | 1,387 | 1,234 | 1,233 | 1,219 |
| 1003 | 1,597 | 2,200 | 2,211 | 1,972 |
| 1004 | 1,085 | 1,129 | 1,160 | 1,336 |
| 1005 | 1,259 | 1,354 | 1,376 | 1,356 |
| wins / mean ratio | | 4 / 1.17 | 4 / **1.171** | 4 / 1.116 |

None reaches the 1.2 ratio on the tuning seeds. v3 (miners + pickup workers; extensions dropped
because each costs 3,000 energy) spends too long setting up to pay back inside 1,000 ticks.
`bots/planner.js` is back to v2b, the best; not frozen and the final test is not run yet.

## Rule v3: a 3,000-tick game (owner asked, 2026-12-19) — written before any 3,000-tick test
Same setup (sealed seeded rooms, same layout for every player), same fixed naive bot
(`5baedbcc…`), same score (controller points), but measured after **3,000 ticks**.
- Pass rule unchanged: planner beats naive in **≥ 8 of 10** rooms AND mean **≥ 1.2 ×** naive.
- Tuning seeds: 1-5 and 1001-1010 (used up). Two candidates are tuned side by side (a 4th room):
  `planner` = v2b (simple workers) and `planner2` = v3x (static miners + pickup workers, with
  extensions at level 2, which may pay back in 3,000 ticks). One of them is chosen on the tuning
  seeds only.
- **New final test seeds: 3001-3010, run once**, with the chosen planner frozen first (hash here).

### Rule v3 tuning (3,000 ticks, tuning seeds 1001-1003) and choice — before the final test
| Seed | naive | planner (v2b) | planner2 (v3x) |
|---|---|---|---|
| 1001 | 6,206 | **9,851** | 201 |
| 1002 | 4,960 | **6,303** | 201 |
| 1003 | 5,633 | **9,014** | 202 |
| wins / mean ratio | | **3 / 1.50** | 0 / 0.04 |

v3x stalled at level 2 (workers put everything into building and filling extensions). Chosen on
tuning seeds only: **v2b**, frozen as `devtools/screeps/bots/planner.js` sha256 prefix
**`8efc715cab49845e`**; naive `5baedbcc692781a4`. The final test (seeds 3001-3010, 3,000 ticks, players idle / naive /
planner) has not been played when this is written.

## Rule v3 final result (2026-12-19): **PASS**
Frozen planner v2b (`planner.js`, sha256 `8efc715cab49845e…`, checked again after the run), 10 new
rooms (seeds 3001-3010), 3,000 ticks each, run once.

| | Result | Rule |
|---|---|---|
| Rooms the planner beat naive | **10 of 10** | ≥ 8 |
| Mean controller points | planner **6,379** vs naive 4,952 → **1.29 ×** | ≥ 1.2 × |
| idle (does nothing) | 0 in every room | — |

Closest room: 3005 (5,705 vs 5,447). Biggest win: 3002 (9,344 vs 5,708).
Data: `docs/screeps-results/screeps-3k-final.jsonl`. This is a local private server
(`screeps-server-mockup`); nothing was deployed to the official Screeps world, which needs the
owner's OK first.

## Online (2026-12-20)
The owner approved entering the official Screeps world, but it is **not done**: playing there
needs Screeps World bought on Steam (paid) and an account token, and the cost ceiling is $0.
It needs the owner (purchase + token), or a free community server that allows bots.
