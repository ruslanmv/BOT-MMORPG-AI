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

## Commander L2 final (rule written 2026-12-24, before any game)
The learned **Commander** (docs/sc2-commander-design.md) on top of Skyfleet's skills, P5 champion.
- **Frozen:** `model.pth` sha256 `ebc18a524c154b4785899a82577d03bfe949068cb56730d9fe9b49fe44759405`
  (private handoff `sc2-commander/models/p5-champion/`). `devtools/sc2/commander/final.py` refuses any other file.
- **Games:** the 4 final maps (EphemeronLE, WorldofSleepersLE, DiscoBloodbathLE, WintersGateLE; never used for
  Commander training or design checks) × 3 races × **Harder** and **VeryHard** × 2 = 48 games, seeds 9101-9148, 30-min
  game-time limit (a timeout is not a win). A crashed game counts as a loss; no re-runs.
- **Pass:** the Commander wins **≥ 70 %** (≥ 17/24) vs Harder **and** ≥ 70 % vs VeryHard. Otherwise FAIL, recorded.
- **Reported, not part of the rule:** the Skyfleet teacher on the same 48 games.
- Run once on the PC (`sc2_commander_final`); results in `docs/starcraft2-results/commander-l2.jsonl` + `verdict.json`.
- StarCraft II is `official_ai_license`: nothing from this is published without the owner's review.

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

## Windows game build check (rule written 2026-12-23, before any game on the PC)

The owner's PC runs the current Windows StarCraft II (version folder `Base98745`), not the Linux 4.10 AI package the
final test used. Before any new footage or package claims, a **build check** confirms the frozen bot still plays well
on it. This is a check of the same frozen bot on a different game build, **not** a new final test.
- Bot: `devtools/sc2/bots.py` sha256 `fac31bd1…` (unchanged). burnysc2 ability IDs regenerated for this build
  (`python -m sc2.generate_ids`); library tables only.
- Games: the 4 final-test maps (EphemeronLE, WorldofSleepersLE, DiscoBloodbathLE, WintersGateLE) × 3 enemy races,
  1 game each vs built-in **Hard** = 12 games (`duel.py --repeats 1`), on the PC.
- **Pass: ≥ 10 of 12 wins.** (Round 1 on Linux was 24/24 vs Hard; the margin allows for the different build.)
  A fail is recorded as a fail; then the bot is not packaged for the Windows build until fixed and re-checked.
- Footage: separate demonstration games on new seeds (`devtools/windows_pc/sc2_live.py`, realtime, live screen
  recording), never mixed with this check. Saved Linux replays do not open in the Windows game version.

## Runnable bot package (built 2026-12-23, NOT published)

`python3 devtools/play/bot_package.py build starcraft2` packages the frozen bot (`fac31bd1…`) with its round-1 final
test counted from `final.jsonl` (24/24 vs Medium, 24/24 vs Hard; rule 95% / 70%), controller `scripted`, manifest
`rights: official_ai_license`. It is kept local (`.dev-data/play/bots-private/`). Before anything is uploaded: the
Windows build check above must pass, the evidence video comes from the PC (`sc2_live.py`), and the owner reviews the
exact package and video (Blizzard's AI and Machine Learning License).
- **Commander L2 final result (2026-12-24, run once on the PC, job 2026-12-24-53c8e4): FAIL.** Frozen model sha256
  `ebc18a52…` checked by final.py; 96 games, no errors or crashes. Commander vs Harder **15/24** (needed 17), vs
  VeryHard **17/24** (pass); the Skyfleet teacher on the same games: 23/24 and 22/24. Overall Commander 32/48 (95 %
  range 53-78 %) vs teacher 45/48 (83-98 %), a real gap (Fisher p = 0.002, `honest_score.py`). By map, Commander vs
  teacher: EphemeronLE 11/12 vs 11/12, WintersGateLE 9/12 vs 12/12, WorldofSleepersLE 9/12 vs 10/12,
  **DiscoBloodbathLE 3/12 vs 12/12**: the learned decisions break down on that map. By race: Protoss 10/16, Terran
  10/16, Zerg 12/16 (teacher 15/16, 14/16, 16/16). Files: `docs/starcraft2-results/commander-l2/final.jsonl`,
  `verdict.json`. The rule is not changed after the final; nothing is published (StarCraft II: owner review).
  Note: final.py nests each game's folder under `<out>/<out>/...` when --out is relative (harmless; results correct).
