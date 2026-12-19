# G09 — OpenTTD: a bounded bus route through the game's own AI interface

Written **before** the route AI was run on any test map (2026-12-19).

## Interface (authorized, offline)
OpenTTD 13.4 (GPL-2.0, apt, free OpenGFX graphics) runs its official **NoAI script interface**
(Squirrel). No screen reading, no input injection: the company is run by an in-game AI script,
the way OpenTTD intends. Runs headless and fast with the null video driver
(`openttd -v null:ticks=N`: about 30,000 ticks = 13 months in under a second without vehicles).
Maps are new random maps (`-g -G <seed>`) with towns joined by public roads
(`build_public_roads`), so a route needs stops, a depot and buses, not road building.

## Task
Over **3 game years** (1990-1992) with the normal starting money and loan, make money with at
most **5 buses** between two towns. The script logs bank and loan every month (`BOTSTAT`).

| Controller | What it does |
|---|---|
| `planner` | Picks the town pair (20-70 tiles apart) whose smaller town is biggest; builds two drive-through stops near the centres, one depot, up to 5 buses |
| `random` | Same building, but a random town pair 20-70 tiles apart |
| `idle` | Does nothing (only pays loan interest) |

**Score:** cash = bank − loan at the last logged month of 1992 (vehicles bought count as spent).

## Splits
Design and tuning maps: seeds 1000-1009. **Final test: seeds 2000-2009, run once**, after the
script is frozen.

## Pass rule (pre-declared)
On the 10 final-test maps: `planner` ends with more cash than `idle` on **≥ 8 of 10** maps, AND
`planner`'s mean cash is higher than `random`'s mean cash.

Honest scope: this is a scripted planner through the official interface, a first G09
capability and baseline. A learned or OllaBridge-chosen route can be compared against it later
under a new rule. Nothing is published.

## Result (2026-12-19): PASS

OpenTTD 13.4 has no `build_public_roads` setting (checked in the program), so the script builds
its own road with a small A* planner (existing road cost 1, new road 4; water, houses and steep
slopes blocked; on a failed piece the tile is blocked and it plans again, up to 6 tries).
Code: `devtools/sim_games/ottd_ai/BotRoute/` + `devtools/sim_games/ottd_route.py`.

Design maps 1000-1009 (used to build and debug, no tuning of the rule): planner > idle on
10/10; mean cash planner **45,388**, random −11,303, idle −6,709.

**Final test, maps 2000-2009, run once** (`docs/g09-results/final-2000-2009.json`):

| Controller | Mean cash after 3 years | Beat idle |
|---|---|---|
| planner | **39,381** | **9 / 10** |
| random | −4,716 | 5 / 10 |
| idle | −6,709 | — |

Rule: planner > idle on ≥ 8/10 ✅ (9) and planner mean > random mean ✅. **PASS.**

The one loss (map 2002): a 90-tile hilly road ate the money, so only 2 buses were bought
(−74,556). Next improvements (new rule needed): cap the road cost or prefer shorter roads,
and keep cash for buses.

Process note: the commit meant to freeze the script before the final test failed silently
(`.gitignore` excludes the results JSON). The script file was not changed between the design
run and the final test (main.nut sha256 prefix `85b32e3633251895`, taken before the test) and
was committed right after.
