# Lux AI 2021 (Kaggle bot competition): rule

Written **2026-12-20 05:40 UTC, before any bot was written or tested.**

**Game:** Lux AI Challenge season 1 (Kaggle 2021): workers gather wood, coal and uranium,
build city tiles and keep them lit through each night; after 360 turns the team with more
city tiles wins. Run **locally** with Kaggle's official engine (`kaggle-environments`
1.33.3); nothing is sent to Kaggle.

**Opponents (built into the engine):** `simple_agent` (mines the nearest resource and
returns to its city; it never builds cities, workers or research, so it is a modest
opponent) and `random_agent`.

**Games:** each map seed is played twice with the sides swapped. A game is won only if our
bot's engine reward is higher than the opponent's.

**Design (tuning):** seeds 1-15 only.

**Freeze:** our bot's file hash is written here and committed before the final test.

**Final (once):** seeds 7001-7040 (80 games per opponent).

**Pass:** our bot wins **at least 90 %** against `simple_agent` **and at least 95 %**
against `random_agent`. Otherwise it fails and the failure is recorded.

## Design results (seeds 1-15, sides swapped)

| Version | vs simple_agent | vs random | What changed |
|---|---|---|---|
| v1 (seeds 1-5) | 4 / 10 | 10 / 10 | workers mine, build next to the city, refuel before night |
| v2 | 4 / 10 | — | + build farther away when no free tile touches the city |
| v3 | 5 / 10 | — | + walk around our city when carrying wood (stepping on it drops the cargo) |
| v4 | 7 / 10 | — | + near night, workers with cargo refuel; no new tiles right before night |
| v5 | 8 / 10 | — | + shortest route around the city (greedy steps got stuck) |
| v6 (seeds 1-5) | 10 / 10 | — | fuel first: never grow a city that can't last a night |
| v6 (seeds 1-15) | 27 / 30 | 30 / 30 | a big city ran dry late and lost every tile at once |
| v7 (seeds 1-15) | **30 / 30** | **30 / 30** | keep fuel for two nights (or every night left) |

**Frozen before the final:** `devtools/lux2021/bots.py` sha256 `59d0cc7450bcc737…`.

## Final result (2026-12-20): **PASS**
Seeds 7001-7040, sides swapped, run once; `bots.py` hash unchanged after the run (`59d0cc74…`).

| Opponent | builder wins | Rule |
|---|---|---|
| simple_agent | **75 / 80 (93.8 %)** | ≥ 90 % |
| random_agent | **80 / 80** | ≥ 95 % |

Data: `docs/lux-ai-2021-results/`. `simple_agent` never builds cities, workers or research,
so it is a modest opponent. Entering Kaggle online would need the owner's OK.

Of the 5 games not won, 4 were ties (both sides kept 1 city tile on maps 7003 and 7017,
played from both sides) and 1 was a real loss (map 7026, first player: our cities died).
