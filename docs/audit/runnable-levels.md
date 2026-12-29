# Runnable games by level (audit, 2026-12-29)

Levels from docs/PROGRESS.md; judged from saved final results only, no final re-run. L4 only where the final used maps, tracks, rooms or airports never used while tuning. L5 not shown for any game.

**Counted (L3 or higher): 18 of 20 games.** By level: L2 2, L3 9, L4 9, L5 0. Players: 4 partly learned, 16 hand-written, 0 fully learned.

| Game | Level | Player | Evidence | Note |
|---|---|---|---|---|
| 0 A.D. | **L2** | hand-written | `docs/0ad-results/final-focus-retreat.jsonl` | Rule passed (better than two simpler rules) but it won only 2 of 10 fights: the natural goal is not reached by itself. Not counted. |
| Beyond All Reason | **L3** | hand-written | `devtools/bar_commander/final/ours.jsonl` | Won 13 of 20 new wars vs BARb medium; one map only, so L4 not shown. |
| Battlesnake | **L3** | hand-written | `docs/battlesnake-results/bs-final-safe.jsonl` | 194/200 vs safe bot on new seeds; same board, no levels: L4 not shown. |
| CarRacing | **L4** | partly learned | `docs/g05-carracing-driving.md (final tracks 300-309)` | Learned steering + speed rule; 0.58 of new generated tracks vs 0.08 straight. |
| ConnectX | **L3** | hand-written | `docs/connectx-results/final-negamax.jsonl` | 99/100 vs negamax; board game without levels. |
| FlightGear | **L4** | partly learned | `docs/g03-flightgear-pilot.md (KSQL, KHWD, KNUQ)` | Learned bank picture model + rule; steady flight at 3 airports never used for training. |
| Google Research Football | **L3** | hand-written | `docs/gfootball-results/final-easy.jsonl, final-medium.jsonl` | 20/20 vs easy, +27 goals vs medium on new seeds; one pitch, no levels. Approve pending (branch feature/football-player). |
| Hungry Geese | **L3** | hand-written | `docs/hungry-geese-results/final-greedy.jsonl` | First in 141/200 vs 3 greedy geese; no levels. |
| Lux AI 2021 | **L4** | hand-written | `docs/lux-ai-2021-results/final-simple_agent.jsonl` | 75/80 vs simple_agent; each seed makes a new map. |
| Lux AI S3 | **L4** | hand-written | `docs/luxai-results/lux-final-seeker.jsonl` | 99/100 vs seeker; new generated maps; learns which tiles score during a game, but the rules are hand-written. |
| Mindustry | **L2** | hand-written | `docs/mindustry-results/final-v11-scores.jsonl` | Beat random and idle on new maps, but held the core 20 minutes on 1 of 5 maps (2 of 10 games). Not counted. |
| Miniworld | **L4** | partly learned | `docs/miniworld-play.md (seeds 1000-1019)` | Learned 'where is the box' + fixed rule; 20/20 new rooms vs random 4/20. |
| Neural MMO | **L4** | hand-written | `docs/neural-mmo-results/final-forager.jsonl` | 40/40, 1.69x the life of the forager; each seed makes a new map. |
| OpenTTD | **L4** | hand-written | `docs/g09-results/final-2000-2009.json` | Richer than idle on 9 of 10 new random maps (one map lost money). |
| Planet Wars | **L3** | hand-written | `docs/planet-wars-results/final-nearest_enemy.jsonl` | 98/100 vs nearest-enemy on new seeds; whether seeds make new maps: not shown. |
| Robocode Tank Royale | **L3** | hand-written | `docs/robocode-results/robocode-final-Spinner.jsonl` | 30/30 vs Spinner and Walls; one arena. |
| Rock-Paper-Scissors | **L3** | hand-written | `docs/rps-results/final.jsonl` | 140/140 vs 7 Kaggle bots; no levels. |
| Screeps | **L3** | hand-written | `docs/screeps-results/screeps-3k-final.jsonl` | Beat the naive bot in 10/10 new rooms; whether rooms have new layouts: not shown; no enemies. |
| StarCraft II | **L4** | hand-written | `docs/starcraft2-results/final.jsonl` | 48/48 vs Medium and Hard on 4 maps never used while tuning. 🔵 owner reviews each public item. |
| SuperTuxKart | **L4** | partly learned | `docs/stk-runnable-design.md (6 unseen tracks)` | Kart Pilot: learned steering + shared speed rule on 6 tracks never seen. |

What is missing: no game shows L5 (learned faster thanks to another game). No player is fully learned end to end.
0 A.D. and Mindustry passed their written rules but do not reach their game goal by themselves, so they are L2 here.
Football is listed with its pending approval (the list had 19 games before it).
