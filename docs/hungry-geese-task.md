# Hungry Geese (Kaggle bot competition): rule

Written **2026-12-19 23:40 UTC, before any bot was written or tested.**

**Game:** Hungry Geese, Kaggle's 2021 simulation competition: 4 geese on an 11x7 wrap-around
board, 200 steps, eat food to grow, crash into bodies or heads and you are out, every 40
steps each goose shrinks. Run **locally** with Kaggle's official engine
(`kaggle-environments` 1.33.3); nothing is sent to Kaggle.

**Opponents (built into the engine):** `greedy` (nearest food, avoids bodies and heads)
and `random`.

**Games:** our bot plus 3 copies of one opponent. Each seed is played **4 times, our bot
in each seat once**. Python's `random` is seeded per game. Our bot **wins** a game only if
its final reward is strictly the highest (a tie for first is not a win).

**Design (tuning):** seeds 1-25 only (100 games per opponent).

**Freeze:** our bot's file hash is written here and committed before the final test.

**Final (once):** seeds 4001-4050 (200 games per opponent).

**Pass:** our bot wins **at least 50 %** of games against 3 `greedy` (a seat alone would be
25 %) **and at least 90 %** against 3 `random`. Otherwise it fails and the failure is recorded.

## Design results (seeds 1-25, our bot in each seat)

| Version | vs 3 greedy | vs 3 random | What changed |
|---|---|---|---|
| v1 (seeds 1-10) | 25 / 40 | 40 / 40 | flood fill, avoid heads, nearest food we reach first |
| v2 (seeds 1-10) | 29 / 40 | — | stay short: the score is mostly survival time, a long body traps itself |
| v2 (seeds 1-25) | **69 / 100** | **100 / 100** | |

**Frozen before the final:** `devtools/geese/bots.py` sha256 `4bbf64c3cf5cac32…`.

## Final result (2026-12-20): **PASS**
Seeds 4001-4050, our bot in each seat, run once; `bots.py` hash unchanged after the run
(`4bbf64c3…`).

| Opponents | Our bot first (strictly) | Rule |
|---|---|---|
| 3 × greedy | **141 / 200 (70.5 %)** | ≥ 50 % (one seat alone: 25 %) |
| 3 × random | **200 / 200** | ≥ 90 % |

Both opponents are the engine's built-in bots. Entering the online Kaggle competition would
be a public entry and needs the owner's OK.
