# ConnectX (Kaggle bot competition): rule

Written **2026-12-19, before any bot was written or tested.**

**Game:** ConnectX (Connect Four, 7 columns x 6 rows, four in a row), Kaggle's long-running
bot competition. Run **locally** with Kaggle's official open-source engine
(`kaggle-environments` 1.33.3); nothing is sent to Kaggle. Move time limit: the engine's
2 seconds; our bot thinks for at most 0.8 s.

**Opponents (built into the engine):** `negamax` (looks 4 moves ahead) and `random`.

**Games:** the built-in bots are deterministic, so every seed starts with **2 random
opening moves** (one per player, chosen from the seed) and then the bots play. Each seed
is played twice with the sides swapped. A draw is not a win.

**Design (tuning):** seeds 1-30 only.

**Freeze:** our bot's file hash is written here and committed before the final test.

**Final (once):** seeds 3001-3050, sides swapped (100 games per opponent).

**Pass:** our bot wins **at least 80 %** of games against `negamax` **and at least 95 %**
against `random`. Otherwise it fails and the failure is recorded.
