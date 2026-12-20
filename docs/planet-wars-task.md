# Planet Wars (Kaggle; the 2010 Google AI Challenge): rule

Written **2026-12-20 04:45 UTC, before any bot was written or tested.**

**Game:** Planet Wars, a bit-exact port of the 2009/2010 Google AI Challenge in Kaggle's
official engine (`kaggle-environments` 1.33.3): two players send fleets between 15-30
planets; after 200 turns the player with more ships wins. Run **locally**; nothing is sent
to Kaggle.

**Opponents (built into the engine):** `nearest_enemy` (every planet sends half its ships
to the nearest planet it does not own) and `random`.

**Games:** each seed is played twice with the sides swapped. A game is won only if the
engine's reward for our bot is higher than the opponent's (a draw is not a win).

**Design (tuning):** seeds 1-20 only.

**Freeze:** our bot's file hash is written here and committed before the final test.

**Final (once):** seeds 6001-6050 (100 games per opponent).

**Pass:** our bot wins **at least 90 %** against `nearest_enemy` **and at least 95 %**
against `random`. Otherwise it fails and the failure is recorded.

## Design results (seeds 1-20, sides swapped)

| Version | vs nearest_enemy | vs random | What changed |
|---|---|---|---|
| v1 (seeds 1-10) | 18 / 20 | 19 / 20 | defend vs fleets in flight; best growth per ship spent |
| v2 | 18 / 20 | 20 / 20 | + keep ships against what a nearby enemy planet could still send |
| v3 (seeds 1-10) | 20 / 20 | 20 / 20 | fix: the defence counted ships already at home as if they stayed, then sent them away |
| v3 (seeds 1-20) | **40 / 40** | **40 / 40** | (checked again after removing an unused line) |

**Frozen before the final:** `devtools/planetwars/bots.py` sha256 `a8dcc35e709010aa…`.

## Final result (2026-12-20): **PASS**
Seeds 6001-6050, sides swapped, run once; `bots.py` hash unchanged after the run (`a8dcc35e…`).

| Opponent | planner wins | Rule |
|---|---|---|
| nearest_enemy | **98 / 100** | ≥ 90 % |
| random | **100 / 100** | ≥ 95 % |

Data: `docs/planet-wars-results/`. Both opponents are the engine's built-in bots. Entering
the online Kaggle competition would be a public entry and needs the owner's OK.
