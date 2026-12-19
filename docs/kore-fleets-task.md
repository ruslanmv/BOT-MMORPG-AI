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
