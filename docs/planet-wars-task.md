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
