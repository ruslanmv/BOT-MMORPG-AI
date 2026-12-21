# Neural MMO 2.0 — survival bot in a shared MMO world (written before any bot was built, 2026-12-19)

**Why this game:** the owner asked for a free MMORPG that runs in the sandbox, to test the
BOT-MMORPG bot. Neural MMO is an open-source (MIT) massively multiplayer world made for AI
agents: 128 players on one 128 × 128 map, food, water, NPCs, combat, skills, items and a market.
It is installed from PyPI (`nmmo` 2.1.2) and runs locally as our own private world; nothing goes
online. It is a research MMO, not a commercial game, so bots are the intended players.

## Setup (checked)
- `uv venv -p 3.10 .dev-data/sims/venv-nmmo && uv pip install nmmo`.
- Each player sees a 15 × 15 window of tiles and the entities in it. Food and water drop by 5
  per tick: a player that does nothing starves at tick ~25. Water is drunk next to a water tile,
  food is eaten by standing on a foliage tile (it regrows). A game lasts up to 1,024 ticks.
- Runner: `devtools/nmmo/arena.py` puts two bots in the **same world**: half of the 128 players
  run bot A, half run bot B (even/odd ids, swapped on the second run of each seed), so they
  compete for the same food and water.

## Bots
| Bot | What it does |
|---|---|
| `random` | moves in a random direction every tick |
| `forager` | baseline like Neural MMO's scripted forager: when food or water is low, walks to the nearest visible foliage or water; otherwise wanders |
| `survivor` | ours (built on design seeds only) |

## Splits
- Design seeds **1-20** (build and tune `survivor`).
- **Final test seeds 501-520, run once** after `survivor` is frozen (sha256 written here first),
  each seed twice with the halves swapped: 40 games against `forager`, 40 against `random`.

## Score and pass rule (pre-declared)
Score = **ticks survived** per player (capped at 1,024), averaged over a bot's players.
`survivor` passes if, over the final games,
- its mean lifetime is **≥ 1.25 ×** `forager`'s **and** it beats `forager` in **≥ 75 %** of games, and
- its mean lifetime is **≥ 2 ×** `random`'s.

## Design results (seeds 1-20, each twice with sides swapped)

| Opponent | Survivor wins | Mean life (ticks) | Ratio |
|---|---|---|---|
| Forager | **40 / 40** | 819 vs 486 | 1.69× |
| Random | **40 / 40** | 831 vs 62 | 13.5× |

**Frozen before the final:** `devtools/nmmo/bots.py` sha256 `88a11b4229bf3cf0…`. The final (seeds 501-520) runs once.

## Final result (2026-12-19): **PASS**
Seeds 501-520, each twice with sides swapped, run once with the frozen bot (`bots.py`
hash `88a11b42…`, unchanged after the run).

| Opponent | Survivor wins | Mean life (ticks) | Ratio | Rule |
|---|---|---|---|---|
| Forager | **40 / 40** | 818 vs 484 | **1.69×** | ≥ 75 % wins and ≥ 1.25× |
| Random | **40 / 40** | 837 vs 62 | **13.6×** | ≥ 2× |

Note: the forager run hit its 1-hour time limit after 38 games (seeds 501-519); the two
missing games (seed 520, both sides) were then played with the same frozen bot and
appended. The outcome was already decided after 38 games. Data: `docs/neural-mmo-results/`.
Everything ran locally on our own Neural MMO world; nothing was put online.
