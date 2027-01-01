# 100 runnable games: plan (2026-12-21)

**Goal (owner, 2026-12-21):** 100 games where our AI really plays (🎮 Runnable, ▶ Play), using the existing plan
(Game Scout 100-game list, model factory, Play runtime in `docs/play-runtime-design.md`). Nothing learned is redone:
watch models stay; a runnable package is added next to them.

**Today: 2 runnable** (CarRacing, FlightGear pilot). Every new one needs the same proof: a pre-declared closed-loop
test on new levels/seeds, a baseline to beat, `play_manifest.json` with verdict PASS, per-step `play-events.v1` logs,
a re-run command and an evidence video. Then the Studio makes the gameplay video.

## The honest count

| | Games |
|---|---|
| Game Scout list | 100 |
| 🔴 restricted (watch only, we never publish) | −7 |
| 🟡 research only / 🔵 official AI licence (owner reviews each item) | 10 (StarCraft II, GTA V story mode, Pokémon Showdown, …) |
| Windows-only (owner's PC worker) | 12 (some overlap with the rows above) |
| **Eligible and runnable in this sandbox** | **~79** |
| **Missing to reach 100** | **~20-25 new eligible games** (see tier E) |

## How each game becomes runnable (five tiers)

Every package says honestly which kind of player it has: `learned` (end to end), `hybrid` (learned part + simple rule,
like CarRacing and FlightGear) or `scripted` (our hand-written bot, no learning). All three really play; the card shows
which.

| Tier | Games (examples) | Player | Teacher / interface | Count |
|---|---|---|---|---|
| **A. Bots we already wrote** | Battlesnake, Screeps, Robocode, Lux S3, Lux 2021, Neural MMO, ConnectX, Hungry Geese, Planet Wars, Rock-Paper-Scissors, Battlecode, Kore Fleets, Football controller | scripted | the game's own bot API; most already have a frozen final test | ~13 |
| **B. Gym-API games with a teacher** | MetaDrive, highway-env, LunarLander, Crafter, Miniworld, ViZDoom, Knights Archers Zombies, NetHack, MuJoCo, Football (learned), PyFlyt / pybullet drones, Unity ML-Agents and Godot RL examples | learned / hybrid | built-in or scripted teacher → student → DAgger → closed-loop gate (the CarRacing recipe) | ~15 |
| **C. Real games with an official AI/bot API** | OpenTTD (AI script), Wesnoth (Lua AI), Widelands, Warzone 2100 (JS AI), 0 A.D. (bot API), Freeciv, Unciv, OpenRA, MegaGlest, Hedgewars, Mindustry, Simutrans, FreeCol, Lichess bot, OGS Go bot, generals.io, CodinGame, DCSS, Brogue, Cataclysm DDA, Shattered Pixel Dungeon | scripted first, learned later | the game's documented AI interface, our own server | ~21 |
| **D. Local games driven by keyboard/mouse** | Xonotic, OpenArena, Armagetron, Red Eclipse, Teeworlds, AssaultCube, Sauerbraten, Unvanquished, SuperTux, Frogatto, Extreme Tux Racer, Stunt Rally, Speed Dreams, TORCS, Luanti, Veloren, Flare, Endless Sky, Pioneer, Naev, Oolite, Vega Strike, Techmino, shapez, OpenClonk, Hypersomnia | learned / hybrid | screen in, synthetic input to a **local window of a free game on our own machine/server only**; needs the allowlist review and the owner's OK before the first one | ~26 |
| **E. New eligible games to fill the gap** | Procgen (16 distinct games: CoinRun, StarPilot, BigFish, Heist, …, [MIT code](https://github.com/openai/procgen/blob/master/LICENSE), [separate art licenses](https://github.com/openai/procgen/blob/master/ASSET_LICENSES.md)), MiniHack, Craftax, PettingZoo originals (Pistonball, Cooperative Pong), MiniGrid | learned | built-in env APIs, fast on CPU | ~20-25 |

A + B + C + D + E ≈ 95-100. SuperTuxKart driving stays excluded (owner: no more driving retries) unless the owner says
otherwise; Windows-only games can add more through the owner's PC worker.

## Pipeline per game (factory "make play")

1. Pre-declare the play test (task, metric, seeds/levels never used, baseline, pass margin) in the game's task doc.
2. Player: reuse our bot (tier A/C) or train a student from a teacher (tier B/D/E) with DAgger rounds.
3. Run the final test once; record `play-events.v1`.
4. If PASS: `devtools/play/<game>_play.py package` → publish `autoteach-<game>-play` → `admin.py approve --kind runnable`
   (checks PASS) → Game Library 🎮 Runnable card → Studio message (package, logs, re-run command).
5. If FAIL: record it honestly; the game stays watch-only until a new idea.

Shared code to build first (so each game is ~1 check-in, not a day): a generic `devtools/play/package.py` (manifest +
logs + evidence from any adapter), the `PlayPolicy` registration in the app, and one adapter template per tier.

## Order (fastest wins first, good-looking games preferred)

1. **Tier A** packages from existing frozen final tests (no new training): ~13 in a few days.
2. **Tier B** students for games with a teacher already in the code (MetaDrive, highway-env, Crafter, Miniworld,
   ViZDoom, KAZ, LunarLander retry).
3. **Tier E** Procgen batch (one recipe, 16 games).
4. **Tier C** official AI interfaces, best-looking first (0 A.D., Wesnoth, Widelands, OpenTTD, Warzone 2100).
5. **Tier D** after the owner's OK on synthetic input for local free games.

Rough pace on this sandbox (4 CPU cores): 1-3 runnable games per day, so about 6-8 weeks to 100 if every test passes;
failures are reported, never hidden.

## Tracking

Game Scout gets a `runnable` count; the Game Library 🎮 Runnable shelf grows with each package; the morning report lists
new runnable games with their play scores.

## Status (2026-12-21, morning)

- Runnable: **2** (CarRacing hybrid, FlightGear pilot hybrid). App ▶ Play / ■ Stop: done (#165, #167).
- Generic builder `devtools/play/package.py` (`build_package`, `validate_manifest`): any game's play script can make a
  package in one call; both published packages pass the same check.
- **Tier A ready to package (13 bots with a passed final test):** Screeps, Battlesnake, Lux S3, Lux 2021, Robocode,
  OpenTTD, Wesnoth (narrow), 0 A.D. (narrow), ConnectX, Neural MMO, Hungry Geese, Rock-Paper-Scissors, Planet Wars.
  StarCraft II round 1 also passed, but it is 🔵 (owner reviews each item). Waiting on the owner's answer "do scripted
  bots count?"; they also need a weights-free package path in the store (bot code + hash instead of model.pth).
- FlightGear game-time HD variant: not passed (0.393 filmed); HD film needs a GPU PC.
- Next: tier B students (highway-env, MetaDrive, Crafter, Miniworld, ViZDoom, KAZ, LunarLander retry), one game per
  few check-ins, each with its pre-declared play test.
- highway-env (tier B): **FAIL** on its pre-declared final test (917 m / 14 crashes vs bar 1,016 m / 12); not runnable. See `docs/highway-driving.md`.
- **Miniworld (tier B, hybrid): PASS** 20/20 new rooms vs random 4/20 → runnable #3 (`docs/miniworld-play.md`). Fast route found: published watch models with >0.95 fresh F1 + a fixed rule (pre-declared) can become runnable players; next ViZDoom (monster left/ahead/right → turn/shoot), Lunar pad, KAZ.
- **ViZDoom (tier B, hybrid): FAIL** 5.75 kills vs spin 4.55, needed +2.0 (`docs/vizdoom-play.md`). Not runnable. Runnable count stays 3 (CarRacing, FlightGear, Miniworld). Next: KAZ (danger/safe → move away) and Lunar pad.

- **Check-in 2026-12-21 16:35 — the "watch model + fixed rule" shortcut is used up for tier B.** It worked for Miniworld,
  where "where is the target?" is the whole task. It failed for ViZDoom (aiming alone is not enough). The remaining
  watch models do not carry what a player needs: KAZ says only "danger / safe" for the whole field (no position, so
  no aiming), and the Lunar pad model says where the pad is but nothing about speed or thrust. Hybrids on top of them
  are not run (they would fail for a reason we already know). The remaining tier B games need **learned players**
  (the CarRacing recipe: teacher → student → DAgger → closed-loop gate), one game at a time; the first such design is
  SuperTuxKart (`docs/stk-runnable-design.md`, waiting for the owner's go). Tier A still waits for the owner's
  "do scripted bots count?". Runnable count: 3.

## Status (2026-12-23): bots count (owner) → runnable 7

- Owner, 2026-12-23: **"yes bots count, package them"**. Hand-written bots with a passed final test count toward the 100,
  labelled honestly as `scripted` ("🤖 bot") everywhere.
- New package type **bot** (no weights): `bot.zip` (frozen bot code) + `play_manifest.json` (play-package.v1,
  `package: "bot"`, controller `scripted`) + `final-test/*.jsonl` + `evidence.mp4`. Builder `devtools/play/bot_package.py`
  counts wins from the saved final files (never typed), refuses a bot whose file changed since its frozen hash or whose
  counted result breaks its written rule. Evidence videos: `devtools/play/bot_evidence.py` (real final-test games only).
- The app downloads and checks a bot (fingerprint against the manifest and the approved list, safe unzip, size limits)
  and **never runs bot code**; ▶ Play opens a small box: game website + bot page. Admin `approve` pins the bot.zip hash.
- Published as 🧪 test worlds (owner: these games are not good-looking): **ConnectX** 99/100 vs negamax, **Planet Wars**
  98/100 vs nearest-enemy, **Hungry Geese** first in 141/200 vs 3 greedy. Runnable: CarRacing, FlightGear, Miniworld,
  SuperTuxKart + 3 bots = **7**.
- Next bots (passed, 🟢): Rock-Paper-Scissors, Lux AI 2021, Neural MMO, Battlesnake, Lux AI S3, Robocode, Screeps,
  OpenTTD, Wesnoth (narrow), 0 A.D. (narrow); each needs its own evidence video. StarCraft II (🔵) waits for the owner.
- 2026-12-23 (later): **Lux AI 2021** bot packaged and approved (won 75/80 new games vs simple_agent, 80/80 vs random;
  evidence: final-test game 7001 filmed in Kaggle's Lux viewer at 8x, `devtools/bot_arena/video/record_steps.js`, because
  the viewer has its own speed/play buttons). Runnable: **8**. Rock-Paper-Scissors needs its own video renderer (Kaggle's
  replay page shows ~74 of 1,000 rounds in 43 s).
- 2026-12-23: **Rock-Paper-Scissors** bot packaged and approved (140/140 vs Kaggle's 7 built-in bots). Evidence video
  drawn from 2 real final-test games re-played on Kaggle's engine (`devtools/play/rps_video.py`, refuses unless the
  re-play gives the saved score). Runnable: **9**. MetaDrive pilot paused (`docs/metadrive-pilot.md`: even the teacher
  reaches the end on 2/5 validation maps; rule decision with the owner).

- 2026-12-24 (night): tier A finished: **Robocode, Lux AI S3, 0 A.D. (narrow), Screeps, Neural MMO, OpenTTD** packaged (all
  test worlds; 0 A.D. goes public with its tutorial) → **runnable 17**. **Wesnoth is not counted:** its "player" only picks
  the faction before the game and the game's own AI plays both sides, so our AI does not play. Next: tier C official AI
  interfaces of good-looking games not started yet (Warzone 2100 first), then tier E (Procgen etc., plain-looking, last).

- 2026-12-29 (games session): **Google Research Football** player (`scripted`, `devtools/gfootball/agent_v6.py`) passed
  the rule written on 2026-12-20, played once on seeds 5001-5020: **20/20 wins vs easy (109:7), +27 goals vs medium
  (12-6-2)**. The old v1 won 9 of 20. Package `autoteach-gfootball-bot` (✅ public, owner rule for this game). Runnable
  count: 20 models for 19 games before → **21 models for 20 games**.
- 2026-12-29 (games session): **Google Research Football, neural network** (`learned`): an MLP on the game's numbers,
  copied from v6 + 4 DAgger rounds, final once on seeds 7001-7020: **19/20 vs easy, +33 vs medium, +11 vs hard**
  (v6 on the same matches: 20/20, +40, +7; not better than its teacher). Package `autoteach-gfootball-neural`
  (✅ public). The first fully learned runnable player. **22 runnable models.**
