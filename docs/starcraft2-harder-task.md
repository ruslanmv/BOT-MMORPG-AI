# StarCraft II, round 2: can Skyfleet beat Blizzard's stronger AI? (rule written 2026-12-20, before any game)

**Question:** Skyfleet won all 48 games against Blizzard's Medium and Hard AI
(`docs/starcraft2-task.md`). Can it beat the next levels, **Harder** and **VeryHard**?

**Opponent:** Blizzard's built-in AI at Harder and VeryHard (both play without cheats), race per game
from Terran / Zerg / Protoss. **Our bot:** Skyfleet (Protoss, programmed strategy, no learning).
Round 1's frozen bot is kept as is; any change here is a new version (`v3+`), tuned on the design maps only.

**Design maps:** AcropolisLE, ThunderbirdLE, TritonLE (same as round 1).
**Final maps (never used before):** CyberForestLE, KingsCoveLE, NewRepugnancyLE, YearZeroLE
(2019 Season 1 ladder). Each final map × each race × 2 games, per difficulty (24 games each).
30-minute game-time limit; a timeout is not a win.

**Freeze:** the bot file's hash is written here and committed before the final.

**Pass:** at least **70 %** wins against **Harder** and at least **50 %** against **VeryHard**.
Otherwise it fails and the failure is recorded (with what went wrong).

## Design (design maps only)

| Bot | vs Harder | vs VeryHard | Notes |
|---|---|---|---|
| v2 (round 1 frozen bot, unchanged) | **7 / 9** | **6 / 8** (one game left no result) | all losses vs Protoss (an early attack at ~5 min hits 4 stalkers + 1 void ray) |
| v3 (`bots_v3.py`: 2nd gateway, 7 stalkers, shield batteries, air weapons 1) | 7 / 9 | — | no better: the defence spending delays the fleet |

**Choice for the final:** v2, unchanged (`devtools/sc2/bots.py` sha256 `fac31bd16ee1e56e…`, the round-1 file),
because v3 did not do better on the design maps. Final: `duel.py --bot v2` on the 4 final maps.
