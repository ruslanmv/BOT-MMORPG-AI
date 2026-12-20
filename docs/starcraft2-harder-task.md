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

## Final result: FAIL (2026-12-20)

Bot unchanged during the final (sha256 `fac31bd16ee1e56e…` checked again afterwards).
Raw games: `docs/starcraft2-harder-results/final.jsonl` (48 rows).

| Opponent | Terran | Zerg | Protoss | Total | Rule |
|---|---|---|---|---|---|
| **Harder** | 2 / 8 | 8 / 8 | 6 / 8 | **16 / 24 (67 %)** | ≥ 70 % ❌ |
| **VeryHard** | 5 / 8 | 8 / 8 | 6 / 8 | **19 / 24 (79 %)** | ≥ 50 % ✅ |

It fails by one game against Harder (17 wins were needed).

**What went wrong:** Terran. On the design maps every loss was against Protoss, so v3's extra
defence aimed at the wrong problem. On the new maps Harder Terran won 6 of 8, with long games
(about 19 minutes of game time) that the fleet didn't finish. Strangely, VeryHard did worse
against us than Harder; with 8 games per race, that difference may just be chance.

**How the final ran (honest note):** the batch script gave each map 40 minutes of real time for
its 6 games. One game on two maps (Harder KingsCove Terran, VeryHard YearZero Terran) ran past
that, and the rest of those maps' games never started, along with Harder NewRepugnancy's two
Protoss games. Those 12 planned games were then played one by one with the same bot, maps,
races and seeds (rows marked `note`), with a 15-minute real-time limit per game. One game
(VeryHard YearZero Protoss, seed 1000) got stuck and counts as **no result, not a win**. No game
was played twice for a better result.

Next step if we come back: a Terran-specific plan, tuned on the design maps with Harder Terran
only, then a new final on maps never used.
