# StarCraft II: rule (written 2026-12-20, before any bot was written)

**Game:** StarCraft II (Blizzard), Linux headless package 4.10 with the official AI interface
(s2client-proto), driven by the open-source `burnysc2` (python-sc2) library. The owner
accepted Blizzard's **AI and Machine Learning License** (2026-12-20). Nothing from Blizzard is
committed or redistributed; the game files live outside the repo (`SC2PATH`). Bots are
allowed: Blizzard made this interface for AI, and AI Arena (aiarena.net) is the bot ladder.

**Opponent:** Blizzard's built-in AI (`Computer`), race chosen per game from
Terran / Zerg / Protoss, at **Medium** and **Hard**.

**Our bot:** plays Protoss, plain rules (no learning yet).

**Design (tuning) maps:** AcropolisLE, ThunderbirdLE, TritonLE (2019 Season 3 ladder).
**Final maps (never used while tuning):** EphemeronLE, WorldofSleepersLE, DiscoBloodbathLE,
WintersGateLE. Each final map is played against each race at each difficulty, twice
(24 games per difficulty). Games end at victory/defeat or a 30-minute game-time limit
(a timeout is not a win).

**Freeze:** the bot's file hash is written here and committed before the final.

**Pass:** our bot wins **at least 95 %** of the final games against **Medium** and **at
least 70 %** against **Hard**. Otherwise it fails and the failure is recorded.

## Design (2026-12-20, design maps only)

| Version | vs Medium | vs Hard | Change |
|---|---|---|---|
| v1 | 9 / 9 | 9 / 9, then 2 / 3 on a re-check | a Terran game hit the 30-min limit: lifted-off buildings hid in a corner |
| v2 | — | **9 / 9** (all won in under 13 game-minutes) | with nothing in sight, the fleet splits and sweeps every base **and the map corners/edges** |

**Frozen before the final:** `devtools/sc2/bots.py` sha256 `fac31bd16ee1e56e…`.
