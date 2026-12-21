# Rock Paper Scissors (Kaggle bot competition): rule

Written **2026-12-20 02:45 UTC, before any bot was written or tested.**

**Game:** Kaggle's Rock Paper Scissors simulation competition: 1,000 rounds; a game is won
by being more than 20 rounds ahead at the end (Kaggle's tie threshold). Run **locally** with
Kaggle's official engine (`kaggle-environments` 1.33.3); nothing is sent to Kaggle.

**Opponents (all 7 built into the engine):** `rock`, `paper`, `scissors`, `copy_opponent`,
`reactionary`, `counter_reactionary`, `statistical`.

**Games:** each seed is played twice per opponent with the sides swapped. Python's `random`
is seeded per game. A game counts as won only if the engine's reward for our bot is positive.

**Design (tuning):** seeds 1-5 only.

**Freeze:** our bot's file hash is written here and committed before the final test.

**Final (once):** seeds 5001-5010 (20 games per opponent, 140 in all).

**Pass:** our bot wins **at least 90 %** of games against **every one** of the 7 opponents.
Otherwise it fails and the failure is recorded. (These built-ins follow fixed patterns; a
pass says our bot finds patterns, not that it beats strong players.)

## Design results (seeds 1-5, sides swapped)

v1 (several predictors, each also tried shifted by one or two signs; play the counter to
the best recent predictor): **10 / 10 against each of the 7 opponents** (checked again after
formatting). **Frozen before the final:** `devtools/rps/bots.py` sha256 `d62baac2d06a6f70…`.

## Final result (2026-12-20): **PASS**
Seeds 5001-5010, sides swapped, run once; `bots.py` hash unchanged after the run (`d62baac2…`).
**20 / 20 against each of the 7 built-in opponents** (140 / 140; rule: at least 90 % against
every one). Data: `docs/rps-results/final.jsonl`. These opponents follow fixed patterns, so
this shows the bot finds patterns; it says nothing about strong players. Entering Kaggle
online would be a public entry and needs the owner's OK.
