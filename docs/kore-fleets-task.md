# Kore Fleets (Kaggle bot competition): rule

Written **2026-12-19, before any bot was written or tested.**

**Game:** Kore Fleets, the 2022 Kaggle simulation competition: a 21x21 space map,
shipyards build ships, fleets fly flight plans to mine "kore", build new shipyards and
attack. Bots are what the game is made for. We run it **locally** with Kaggle's official
open-source engine (`kaggle-environments` 1.33.3, Apache-2.0); nothing is sent to Kaggle.

**Opponents (built into the engine):** `balanced` (mines, expands and attacks; the
strongest built-in), `attacker`, `miner`.

**Game result:** the player with more kore at the end (the engine's reward) wins. Each
seed is played twice with the sides swapped. Python's `random` is seeded per game, so
games can be replayed.

**Design (tuning):** seeds 1-30 only (60 games per opponent).

**Freeze:** our bot's file hash is written here and committed before the final test.

**Final (once):** seeds 2001-2050, sides swapped (100 games per opponent).

**Pass:** our bot wins **at least 70 %** of games against `balanced` **and at least 80 %**
against `attacker` and against `miner`. Otherwise it fails and the failure is recorded.

## Design progress (seeds 1-5, sides swapped, vs `balanced`)

| Version | Wins | What changed / what we learned |
|---|---|---|
| balanced vs balanced | 5/10 | the map decides a lot: the same side won both games of a seed, so sides must be swapped (they are) |
| v1 | 3/6 (seeds 1-3) | best round-trip mining; lost every game as first player, knocked out early |
| v2 | 3/10 | + home guard (80 % of nearby enemy ships): still knocked out |
| v3 | 2/10 | + avoid routes that meet a bigger enemy fleet |
| v4 | 0/10 | + hold ships home to save for a new shipyard: deadlock (no mining, no kore, no ships) |
| v5 | 3/10 | v3 + lower expansion bar (40 ships per shipyard) |

**Paused 2026-12-19** at about 30 % against `balanced` (rule needs 70 %); no final test was
run, so seeds 2001-2050 are unused. The built-in bot founds shipyards faster (5-6 by step
220 vs our 2-3) and each shipyard's spawn limit grows with time held. Next ideas: found
shipyards early with small fleets, and mine with fewer, bigger fleets.

**v6 try (2026-12-20, seeds 1-5 only):** founding shipyards earlier (40, 30, 25 or 20 ships
per shipyard; stop 80-120 steps before the end) changed nothing: 3/10 in every setting. The
expansion rule is not what limits the bot. Still paused; final seeds unused.
