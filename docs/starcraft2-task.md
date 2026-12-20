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

## Final result (2026-12-20): **PASS**
4 new maps (Ephemeron, World of Sleepers, Disco Bloodbath, Winter's Gate) × 3 races × 2 games,
run once; `bots.py` hash unchanged after the run (`fac31bd1…`).

| Blizzard AI | Wins | Longest win | Rule |
|---|---|---|---|
| Medium | **24 / 24** | 10.8 game-min | ≥ 95 % |
| Hard | **24 / 24** | 12.7 game-min | ≥ 70 % |

Data: `docs/starcraft2-results/final.jsonl`. Honest scope: Blizzard's Hard AI is a mid-level
opponent (above it: Harder, VeryHard, Elite and cheating levels), and void rays are a known
weak spot of the built-in AI. Strong human-made bots on AI Arena are much tougher.

**Watch it:** `docs/starcraft2-results/replays/skyfleet-vs-hard-zerg-thunderbird.SC2Replay`
(a design-map win vs Hard Zerg; open it in StarCraft II on a PC). The Linux AI package has no
graphics, so videos and a tutorial need a PC with StarCraft II to record the replay.

**Online:** the free bot ladder is AI Arena (aiarena.net). Entering needs an AI Arena account
(the owner's login) and uploading the bot; it costs nothing.
**Next (new rule first):** Harder and VeryHard AI.

## Demonstration matches (2026-12-20, for video production; NOT the final test)
New seeds (9001-9003), design maps, the same frozen bot (`bots.py` sha `fac31bd1…`, checked by
`devtools/sc2/demo.py`, which adds a snapshot log every 10 game-seconds and saves the native replay).

| Map | Enemy | AI | Seed | Result | Game minutes |
|---|---|---|---|---|---|
| AcropolisLE | Terran | Hard | 9002 | **Victory** | 9.1 |
| ThunderbirdLE | Zerg | Hard | 9001 | **Victory** | 9.4 |
| TritonLE | Protoss | Hard | 9003 | **Victory** | 12.2 |

Files: `docs/starcraft2-results/demonstrations/` (`.SC2Replay`, `.events.jsonl` with snapshots,
first_contact, own_army_lost, enemy_structures_down and result, and a `.json` summary).
Editorial note: "won all 48 test matches" is supported (final run, every game a victory); Skyfleet is a
programmed strategy bot, not a trained neural network.

## Map view videos for YouTube (2026-12-20)

The Linux game package has no graphics, so `docs/starcraft2-results/mapview/` has 3 new
**demonstration** games (not the final test), each Victory vs Hard, with the same frozen bot
(`fac31bd1`): Thunderbird vs Zerg (586 game-s), Acropolis vs Terran (560 game-s), Triton vs Protoss (758 game-s).
- `*.positions.jsonl.gz`: map layout (walkable area, height, minerals) + every unit and building
  position twice per game-second (`demo.py --positions`).
- `gameplay/*-mapview.mp4`: a top-down map view drawn from that data (`render_mapview.py`):
  ours blue, enemies red (only while visible), buildings squares, aircraft ringed, 60 s, 30 fps,
  1280x720, no overlay. The `.json` next to each video records the speed and provenance.
- `demo-*.events.jsonl` (first contact, losses, structures down, result) and the native `.SC2Replay`.
