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
