# Mindustry (players' rating 94 % of 10,004 on Steam) — task doc

Mindustry is a free, open-source (GPL-3.0) factory + tower-defence game: build mining and conveyor lines, then turrets
that hold off enemy waves. The official builds are free on GitHub (the Steam copy is paid); we never bundle the game.

## Feasibility (2026-12-24): PASS
- The official headless server (`server-release.jar`, v8 build 160.9, 19 MB, Java 21) runs in this CPU sandbox at
  **61 FPS using 29 MB**; 18 built-in survival maps; `runwave` forces waves; `status` reports wave / units / enemies.
- The server's own JavaScript console (`js ...`, an official admin feature) reads the full game state: wave number,
  enemy team (crux), our core (core-shard at 116,73 on Fortress) and its items (100 copper at start), and exposes the
  game's build-order type (`BuildPlan`). So a bot can play through the game's normal rules.
- Probe: `bash devtools/mindustry/probe.sh [map]`.

## Rule draft (to be frozen before any final, then run once)
- **Game:** survival, waves every 60 s (faster than default to keep tests short), 20 minutes of game time or until the
  core falls. Our bot plays the `sharded` team through **one builder unit (alpha, the same unit a player gets)** and
  normal build plans that cost core resources: no instant builds, no free items, no editing the map.
- **Score:** the wave reached when the core falls (or the last wave at 20 min).
- **Baselines:** `idle` (does nothing) and `random` (places affordable random blocks near the core).
- **Design maps:** Fortress, Labyrinth, Glacier. **Final maps (never used while designing):** Ancient_Caldera, Triad,
  Fork, Maze, Islands — 2 seeds each = 10 games.
- **Pass:** our bot's score beats `idle` and `random` in ≥ 8 of 10 final games, and its mean is ≥ 1.5× random's.

## Design round 0 (2026-12-24, design map Fortress)
Runner `devtools/mindustry/run_game.py` (one game per policy, own folder and port, several at once); bots in
`devtools/mindustry/bots/` (`miner.js` v0: drills on the nearest copper/lead, shortest conveyor path to the core, a duo
fed directly by each copper drill; `random.js` baseline). The builder unit built a duo through a normal build plan
and the core paid 35 copper: fair play works.
- Calibration with a wave every **20 s**, 6 min: idle fell at wave 5, random at 7, miner v0 at 7. Too harsh for
  everyone and v0 no better than random yet. Next calibration at the drafted 60 s.

## Next
1. Bot v0 (JavaScript run in the server, or a small Java plugin): mine copper with drills + conveyors to the core,
   then ring the core with duos fed by copper; repair. 2. Baselines. 3. Design rounds on the 3 design maps. 4. Freeze,
   final, evidence video (renderer from the game's state, as for Robocode / Neural MMO), then package and tutorial.
