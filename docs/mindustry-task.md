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
- **Design maps:** Fortress, Labyrinth, Tendrils (Glacier, Passage and Veins have enemy bases instead of waves: not used). **Final maps (never used while designing):** Ancient_Caldera, Triad,
  Fork, Maze, Islands — 2 seeds each = 10 games.
- **Invalid games:** a game where the bot script did not report "loaded" (or the server failed to start) is invalid and
  re-run with the same map and seed; every other game counts, including crashes after loading (= the wave reached).
- **Pass:** our bot's score beats `idle` and `random` in ≥ 8 of 10 final games, and its mean is ≥ 1.5× random's.

## Design round 0 (2026-12-24, design map Fortress)
Runner `devtools/mindustry/run_game.py` (one game per policy, own folder and port, several at once); bots in
`devtools/mindustry/bots/` (`miner.js` v0: drills on the nearest copper/lead, shortest conveyor path to the core, a duo
fed directly by each copper drill; `random.js` baseline). The builder unit built a duo through a normal build plan
and the core paid 35 copper: fair play works.
- Calibration with a wave every **20 s**, 6 min: idle fell at wave 5, random at 7, miner v0 at 7. Too harsh for
  everyone and v0 no better than random yet. Next calibration at the drafted 60 s.

- Calibration at **60 s** waves, Fortress, 12 min: idle wave 3, random 5, miner v0 3. Two early units destroy an
  unguarded core in ~2 min, so the core needs its own fed turrets.
- **v1:** a path ending at the core ends in a router that feeds the core and 2 duos: Fortress 4, Labyrinth 9, Tendrils 8.
  Trace (runner now logs core HP, duos, armed duos, copper): copper stayed at 0 all game: one drill is too slow and its
  copper all went into turret ammo, so the bot could not afford anything else.
- **v2:** economy first (4 drills, no turrets), then alternate duos beside routers and more drills; a second router on
  the trunk: **Fortress 7, Labyrinth 9, Tendrils 8**. Economy works, but copper piles up unspent (151-634 at the end)
  with only 4-6 duos.
- Next (v3): spend the copper (duo whenever affordable, new router clusters when sides are full, walls in front),
  then baselines on all 3 design maps, then freeze and run the final once.

- **v3:** spend copper: duo whenever affordable, new router on the trunk when sides are full: Tendrils **10**,
  Fortress 5 (copper went to drills/conveyors, 2 duos), Labyrinth 7, but that game's bot never loaded (1 building):
  **runner bug** — the runner now waits for the bot's "loaded" line, retries once, else the game is invalid (rule above).
- **v4:** drills capped at 8; when no router side is left, a duo fed straight by a copper drill: **Labyrinth 9 vs idle 3**,
  Tendrils 10, Fortress 5 (copper far away + two early spawns: a turret must come before the drills there).
- **Correction (2026-12-25): the `random` baseline had never built anything.** Rhino's `Rand.random(0, 3)` returns a
  decimal, so its block was always "undefined" and every move failed. All random scores above are really "a builder unit
  that stands there". Fixed; it now builds (first run kept in `docs/mindustry-results/design-v5-broken-random.jsonl`).
- **v5** (one router-fed duo before the drills), 60 s waves, up to 12 min, seeds 1 and 2 (`design-v5.jsonl`); wave reached:

  | Map | idle | random (repaired) | v5 |
  |---|---|---|---|
  | Fortress | 3 | 5, 5 | 7, 7 |
  | Labyrinth | 3 | 8, 8 | 11, 9 |
  | Tendrils | 3 | 6, 6 | 8, 7 |

  v5 beats random in 6 of 6, but its mean is only 1.29x (8.2 vs 6.3); the rule needs 1.5x. **Not frozen, no final.**
- Open: in 1 of 15 Fortress games the bot loaded but never built (copper stayed 100). Not reproduced since; the trace now
  logs the builder's position, plans and next block. Until the cause is known, such a game counts as it is.
- **v6** (rebuild destroyed blocks; spend copper when no more ore is in reach; `design-v6.jsonl`): Fortress 6, 6;
  Labyrinth 8, 10; Tendrils 10, 9. Mean 8.2, the same as v5: it also "rebuilt" the map's old scrap walls far away, and
  with little copper and no working drill it could never afford the next one.
- **v7** (`design-v7.jsonl`): with nothing to build, the builder unit **mines copper itself** with the game's own "mine"
  command, as players do (about 5 pieces a second, far more than a drill), and flies back to build. Up to 14 drills, one
  drill for every two turrets.

  | Map (seeds 1, 2) | random | v5 | v7 |
  |---|---|---|---|
  | Fortress | 5, 5 | 7, 7 | **10, 10** |
  | Labyrinth | 8, 8 | 11, 9 | **9, 12** |
  | Tendrils | 6, 6 | 8, 7 | **12 (survived), 8** |

  Beats random in 6 of 6, mean 10.2 vs 6.3 = **1.61x** (the rule needs 1.5x). These are design maps, so this is no verdict.
- Not frozen yet: the margin is thin, and in the lost games 800-1650 copper lay unspent while most turrets had no ammo.
- **v8** (`design-v8.jsonl`, now 20 min as the rule says): when enemies are on the map or copper is left over, the unit
  takes a stack at the core, flies to an empty turret and drops it in, as players do; spare copper buys a ring of turrets.
  Fortress 12, 10; Labyrinth 16, 18; Tendrils 10, 12. Mean 13.0 = 2.05x random, 6 of 6. Fault: in about half of the
  games the unit got stuck at the core: still in mining mode, so every stack it took went straight back.
- **v9** (`design-v9.jsonl`): leaves mining mode first. Fortress **5**, 10; Labyrinth 18, 20; Tendrils 20, 20 (three games
  survived the 20 minutes). Mean 15.5 = 2.45x. Fortress seed 1 still got stuck from the start: the last mined tile stays
  set after the command changes.
- **v10** (`design-v10.jsonl`): also clears that tile. Fortress 9, 15 (extra seeds 3, 4: 10, 13); Labyrinth 20, 20;
  Tendrils 20, 18. Mean over the six usual games 17.0 = 2.68x. No game stuck at the core any more. New fault: with no
  copper left the unit waited at a half-built turret (`copper=0, plans=1`) and stopped mining.
- **v11**: puts such plans aside after 3 seconds without copper, mines, and builds them when it can pay; rebuilds
  destroyed blocks only when it can pay for them.
  `design-v11.jsonl`: Fortress 14, 13 (extra seeds: 13, 16); Labyrinth 20, 20; Tendrils 20, 20. Mean 17.8 = 2.82x,
  6 of 6, four games survived the 20 minutes, no stuck unit seen.

## Final (frozen 2026-12-25, before any final map was played)
- Frozen files: `devtools/mindustry/frozen-v11.sha256` (bot, random baseline, game runner). Test: `devtools/mindustry/final.sh`,
  run once: Ancient_Caldera, Triad, Fork, Maze, Islands x seeds 11 and 12, each played by our bot, `random` and `idle`,
  waves every 60 s, 20 minutes. The rule above is unchanged; a tie does not count as beating a baseline.

## Next
1. Bot v0 (JavaScript run in the server, or a small Java plugin): mine copper with drills + conveyors to the core,
   then ring the core with duos fed by copper; repair. 2. Baselines. 3. Design rounds on the 3 design maps. 4. Freeze,
   final, evidence video (renderer from the game's state, as for Robocode / Neural MMO), then package and tutorial.

### Result: PASS (2026-12-25, `docs/mindustry-results/final-v11-scores.jsonl`, 30 valid games, frozen files checked before)
| Final map | our bot (seed 11, 12) | random | idle |
|---|---|---|---|
| Ancient_Caldera | 16, 18 | 5, 5 | 3, 3 |
| Triad | 9, 12 | 5, 6 | 3, 3 |
| Fork | 16, 14 | 6, 6 | 4, 4 |
| Maze | 20, 20 (survived) | 7, 7 | 4, 4 |
| Islands | 17, 16 | 5, 5 | 4, 4 |

- Beats both baselines in **10 of 10** games (needed 8); mean wave **15.8 vs 5.7 = 2.77x** random (needed 1.5x).
- **What this is and is not:** a hand-written bot that reads the game's own state through the server console, not a model
  that learned from the picture. `random` is a weak opponent (it builds few turrets and rarely loads them). Our bot holds
  the whole 20 minutes on one of the five maps; the core still falls on the other four. It uses only copper and duos.
- Weakest map: Triad (few turrets had ammo at the end). Ideas for a later version, with new final maps: graphite ammo, hail
  and lancer turrets, walls, repair.
- Before publishing: a video with graphics (the server has none) and a tutorial.
- **Published 2026-12-25:** bot `ruslanmv/autoteach-mindustry-bot` (test world, runnable), tutorial "Can AI Hold Off 20 Waves?",
  Game Library card. The score is the wave when the core fell (`wave`), not the last status line (Islands 11: 17, not 16).
