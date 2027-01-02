# Lessons learned (read this before improving models or bots)

One page of what worked, what failed and why, from every model and bot built in this
repo. Keep it short and honest: add a line when you learn something, never delete a
failure. Details live in the linked docs. The player-facing version of the model
lessons is `src/bot_mmorpg/plugins/ai_training/recipes.py` (Premium → "Tips for your
type of game"): update both together.

## 1. The process that keeps results honest

- [Forward camera on Test 01](../devtools/outdoor_map/CAMERA_FOLLOW.md), 2026-12-31.
  Bright roads can hide the minimap view cone. Subtract the clean map
  and steer toward the road interior. Keep scoring on the drawing.
  A to B passed on the third attempt, with 84/86 views within 30
  degrees of travel. There was no live fight on that leg.

- [Minimap practice](../devtools/outdoor_map/checks/ROCK_RISK.md), 2026-12-31.
  Remembering visual evidence alone raised arrivals from 18 to 41 out
  of 60 but also raised falls from 6 to 17. Pricing a fall as a lost
  attempt gave 47 arrivals and 4 falls. Track bumps separately, as
  they rose from 24 to 53 even with zero exact repeats.

1. **Write the pass rule first** (`docs/<game>-task.md`): opponent/baseline, design
   seeds or maps, final seeds or maps, the exact bar. Commit it before any test.
2. **Tune only on design seeds/maps/tracks.** Choose between variants on a
   validation split, never on the final test.
3. **Freeze**: write the sha256 of the bot/model in the doc and commit it.
4. **Run the final once** on new seeds/maps. Re-check the hash after.
5. **Record pass or fail**, including when it fails. Never loosen a gate or re-run a
   final to fish for a pass. If a test design was flawed (e.g. too few examples of a
   class), say so and design a new final with new seeds.
6. Save the script that did it (`devtools/...`) and add it to a README table.

Keep timeouts in the denominator. The [Blobby Volley 2 student](blobby-volley-results.md) won 9 of 48 and timed out 35 times. The teacher timed out 38 times. The [attack teacher](blobby-volley-v2-results.md) scored faster in practice, but the student won only 8/48 on a different comparison. Check that each opponent can serve and finish a point before training.

Compare neural players with the strongest cheap rule too. The [FooBillard++ student](foobillard-factory.md) made 219/240 clean pots, far above random (64) and close to smallest cut (215). The two chose the same pocket 232 times.

Isolate each decision. On [five-ball tables](foobillard-multi.md), holding the student's target and pocket fixed showed exactly what variable power added, 17 wins gained and one lost across 300 layouts.

Teach braking as well as turning when the engine gives you checkpoint geometry.
In [Dust Racing 2D](dust-racing-results.md) earlier braking labels on the same
examples fixed a development timeout. The student finished 4/5 new circuits,
the full-throttle rule 2/5 and the teacher 5/5. Keep the time limit visible.

## 2. Picture models (AutoTeach)

| Lesson | Evidence |
|---|---|
| Teach things that look the same on every level (cars, karts, enemies, menus, horizon) | STK kart close 72% on 6 new tracks; MetaDrive 93%; FlightGear bank 92% |
| Things that change per level (road shape, ground colour) fail on new levels | STK road/steer models failed; see `docs/free-games-ai-play-plan.md` |
| Split by level/track/map, not by frame: neighbour frames leak and inflate scores | every fresh test |
| Fewer than ~40 pictures of a class means a weak class | Luanti sand 0.06; Widelands wasteland; SuperTux night |
| Re-estimate BatchNorm after short training (MobileNetV3 BN momentum 0.01), or eval collapses to one answer | `runner.recalibrate_batchnorm`; Smart Base B0 first run was an artefact |
| Always compare with guessing (most common answer) | every model card |
| Teach the model to find walkable tiles and trees, then plan the route and apply the recipe | [Crafter](crafter-play.md) crafted a pickaxe on 40/40 new worlds vs 22/40 for the blind gatherer |
| Learn action scores from the script and test on new worlds. Record the inventory before each move. | [Crafter](crafter-student-task.md) 19/20, one death. [DoorKey](minigrid-ranker-task.md) 80/80 with full maps and separate weights. |
| Verify neural players without their teachers. Test the saved inputs and weights in isolation. | [Two-game factory](neural-student-factory.md) checks parity, control order and exports with no scripts. Game success still requires fresh trials. |
| Driving: let a simple rule set the speed, learn only steering | CarRacing student 58% of new tracks, never on grass |
| Warm up the model before a real-time control loop, or the safety watchdog stops it | CarRacing G05 |
| Shared "Smart Base" models did not help (18/18 runs worse than from zero); gentler training on top of the base made it worse, so the base features themselves are the problem | `docs/genre-base-models.md` (three tries, all FAIL) |
| A scripted or game-AI "driver" must be named honestly in videos | FlightGear tutorial fix |

## 3. Bots in games built for bots (online-allowed, run locally)

| Game | Result | What made the difference |
|---|---|---|
| Battlesnake | PASS | flood-fill space check + avoid head-to-head with longer snakes (`docs/battlesnake-duel-task.md`) |
| Screeps (private server) | PASS 10/10, 1.29× | economy planner; stronger "fill every extension" version stalled at level 2: spend energy on upgrading too (`docs/screeps-economy-task.md`) |
| Lux AI S3 | PASS 99/100 | learn which tiles score from the point change **after** the move (v1 credited the previous tile); use map symmetry for unseen relics (`docs/luxai-s3-task.md`) |
| Robocode Tank Royale | PASS 30/30 | the bot object persists between rounds and the turn counter resets: reset state in `onRoundStarted` (v2/v3 froze); wall smoothing instead of flipping direction; circular aim for circling enemies (`docs/robocode-task.md`) |
| OpenTTD | PASS | official GameScript/AI API only |
| Wesnoth | PASS (narrow) | — |
| Neural MMO 2.0 | PASS 40/40 (1.69× life) | remember tiles, BFS to water/food, drink/eat to 90 before leaving, avoid NPCs (`docs/neural-mmo-task.md`) |
| StarCraft II | PASS 48/48 (Medium + Hard, new maps) | void rays beat the built-in AI; when nothing is in sight, split the fleet and sweep bases **and map corners** (Terran buildings lift off and hide); headless Linux package 4.10 + burnysc2, `Maps` symlinked to `maps` |
| StarCraft II round 2 | FAIL (Harder 16/24, needed 17; VeryHard 19/24) | design maps showed only Protoss losses, the new maps showed Terran (2/8 vs Harder); a design set can hide a whole weakness. Give each game its own time limit: a per-map batch limit cut off 12 planned games, which had to be finished one by one |
| Xonotic (design, no final yet) | no version beats stock havocbot yet (best: v1 0.94 kills ratio) | headless works (`bot_join_empty 1`, `slowmo 20`, ~20 s per 5-min match). **Run a stock-vs-stock (A/A) check first:** bot names/list order gave a hidden 11-18 lean; cancel it by alternating which name group runs our code. Kill totals are steadier than match wins. Random strafing and item hoarding made our bots worse |
| Google Research Football (design, paused) | best hand-written controller 45% wins vs easy (rule needs 70%) | builds on Ubuntu 24.04 from source with Python 3.12 (Boost.Python); 3D renders on CPU. Sticky actions (dribble, sprint, directions) stay on until released: forgetting to release one ruined v4. More hand rules made things worse; next is learning |
| Google Research Football player v6 (2026-12-29) | **PASS** 20/20 vs easy, +27 goals vs medium (`docs/gfootball-task.md`) | v1-v5 added rules on top of a greedy player and plateaued at 45%. v6 looks ahead before each move (8 run directions and every pass, scored by how much closer to a shot and which opponent gets there first). The biggest jump came from making it **less careful**: lowering the cost of a blocked direction (3.0 → 0.8) took easy from 9/16 to 24/24. Sliding tackles gave away free kicks. A 4-core practice runner (`practice.py`) made 48 matches take ~5 min |
| Google Research Football "where is the ball" model | PASS fresh test: 744/863 (86%), macro-F1 0.86 on 3 new matches (guess 0.19); published under 🧪 Test worlds | the game's raw state gives exact labels (ball x) with every rendered 640x360 frame at ~18 steps/s on CPU; a screen model was the quick win where hand-written play rules plateaued |
| MuJoCo Humanoid "standing / falling / down" model | PASS fresh test: 1,022/1,125 (91%), macro-F1 0.88 on 15 new falls (guess 0.27); published under 🧪 Test worlds | render with `MUJOCO_GL=egl` (osmesa fails here); random actions with a per-episode strength give all three poses; "falling" is the weak class (F1 0.74): borderline heights, a gap between classes could help next time |
| Armagetron Advanced "round phase" model | PASS fresh test: 421/619 (68%), macro-F1 0.69 on 3 new sessions (guess 0.24); 🧪 Test worlds (retro look) | `CONSOLE_LADDER_LOG` streams the game log to stdout, so screen grabs line up with game time without any API; a fresh var dir replays the first-run setup, which starts a local game with three Return presses |
| OpenArena "which arena" model | PASS fresh test: 506/764 (66%), macro-F1 0.66 on 5 new matches (guess 0.07); 🧪 Test worlds | ioquake3 renders on llvmpipe; spectator `follownext` gives moving bot views; similar-looking stone maps are the weak spot, so pick visually distinct maps |
| Xonotic "which arena" model | PASS fresh test: 316/494 (64%), macro-F1 0.63 on 5 new matches (guess 0.07); public (modern look, owner rule) | DarkPlaces command-line `+alias` with quoted `;` does not survive: put aliases and `defer` lines in a cfg under the userdir and `+exec` it; send `togglemenu 0` more than once on software GL |
| Xonotic clean capture | PASS check-presentation (150/135) after a first real-time try failed (59/135) | when software GL renders under 30 fps, slow the game down (`slowmo`) and grab at 30×slowmo fps: every frame is a real game frame and 30 fps playback is real game speed; say so in the provenance |
| [Xonotic temporal fighter](xonotic-temporal.md) | Synthetic traces caught an ally hidden by a stronger enemy peak one cell away | Find peaks separately for opponents and potential allies. After a missed detection, require two fresh clear frames before firing again. |
| Veloren time-of-day model | v1 (1 world) not published (dusk F1 0.00); v2 (3 worlds, 562 pictures) PASS: 45%, macro-F1 0.50, public | chat-driven games: Escape, chat key, numeric arguments; more training worlds fixed a missing class (0.30 → 0.50); seed 101 crashed the client |
| Lab-2 near-duplicate filter (Widelands) | NO WIN: +0.03 mean fresh macro-F1 but within seed spread; both recipes fail the gate on 1 of 3 seeds | small datasets swing a lot between training seeds: always compare challengers over 3+ seeds, and fix data size and variety before sampling tricks |
| First runnable model (CarRacing play package) | PASS: frozen G05 student replayed the 10 final tracks and reproduced 0.5781 exactly; published as kind runnable | a play package = weights + play_manifest (rule, baselines, verdict) + per-step play logs + re-run command; replay the frozen model, never retrain or re-select on the final tracks |
| Second runnable model (FlightGear play package) | PASS on the recorded 9 flights; re-runs 0.54-0.62 (real time, not identical) | real-time sims cannot reproduce exactly: keep the recorded evidence, add fresh re-run logs and say "close, not identical"; recording the screen while the AI plays steals CPU from its decisions |
| FlightGear game-time HD variant | NOT PASSED: filmed flight 0.393, probe 0.508; batch cut by a sandbox restart | on llvmpipe FlightGear answers its property server once per drawn frame: a bigger window means fewer control steps even in game time; HD filming of heavy 3D sims belongs on a GPU machine; long batches die when the sandbox restarts, so keep each check-in step short |
| highway-env driving student (tier B) | FAIL on the final test: 917 m / 14 crashes of 20 vs bar 1,016 m / 12 (keep 508 m / 20) | one picture without motion cannot judge closing speed in traffic; rare actions (lane changes ~4% of teacher moves) limit imitation; more data helped a lot (505 → 935 m on validation), DAgger rounds did not |
| Miniworld hybrid player (tier B) | PASS: 20/20 new rooms (random 4/20) → runnable #3 | a strong watch model (fresh F1 > 0.95) plus a fixed, pre-declared rule is a fast, honest route to a runnable player; label it hybrid |
| Pokémon Showdown (design) | best hand-written bot 87.9 % vs random over 1,000 battles (rule 90 %), 82 % vs max-power (rule 60 %) | 300-battle runs swing about ±2 points; measure on 1,000 paired seeds before believing a gain (v4's 90.3 % on 300 was luck). Against a random opponent, more switching = free hits for it. Next lever: the simulator's own random-battle sets reveal the opponent's real moves |
| Lux AI 2021 (Kaggle) | PASS 75/80 | fuel first: a city that runs dry at night loses every tile at once, so refuel for two nights before growing; never walk a loaded worker through your own city (it drops the cargo); plan routes, not greedy steps (`docs/lux-ai-2021-task.md`) |
| Planet Wars (Kaggle) | PASS 98/100 | compute the ships a planet must keep from zero (fleets in flight + what a close enemy planet can still send), never from its current garrison: the v1/v2 bot sent away ships it needed and lost its home (`docs/planet-wars-task.md`) |
| Rock Paper Scissors (Kaggle) | PASS 140/140 | several simple predictors, each also tried shifted by one or two signs; play the counter to whichever scored best recently (`docs/rps-task.md`) |
| Hungry Geese (Kaggle) | PASS 141/200 first vs 3 greedy | the score is mostly survival time: staying short (no food once 6 long) raised wins from 62 % to 72 %; flood fill + avoid cells another head can reach (`docs/hungry-geese-task.md`) |
| ConnectX (Kaggle) | PASS 99/100 | plain alpha-beta search with bitboards and iterative deepening inside a 0.8 s budget; random opening moves per seed because the built-in bots are deterministic (`docs/connectx-task.md`) |
| Kore Fleets (Kaggle) | paused (~30 % vs built-in) | the built-in bot wins by founding shipyards faster; a "save ships to expand" rule deadlocked (no mining, no income). Kept: home guard sized to nearby enemy ships; predict enemy fleet paths and avoid bigger fleets (`docs/kore-fleets-task.md`) |
| Battlecode | 11/16, no pass yet | shared mine spots did not help; next: attack the enemy king early (`docs/battlecode-task.md`) |
| Hedgewars | FAIL (v1, v2) | a learned aim lost to the "ignore wind" rule; next: learn only a correction to that rule |
| Warzone 2100, LunarLander | FAIL | recorded in their docs |
| 0 A.D. | PASS, narrowly (focus_retreat −0.7 vs focus −0.8) | attack orders on unseen enemies are dropped: walk closer first; wounded soldiers stepping back won the deciding fights; re-order only stalled enemy soldiers | re-order only enemy soldiers that stood still while nobody was hurt (re-ordering everyone cancels attacks); score timeouts by soldiers left (`docs/0ad-feasibility.md`) |
| Mindustry | PASS 10/10 (2.77x random) | hand-written bot; feeding turrets by hand and mining by hand mattered more than more drills |
| Endless Sky | blocked | no official bot interface usable here |

General: start from the game's own example bot, measure it, then beat it with plain
rules before trying learning. Check asymmetric results (first vs second player): a big
gap is usually a bug, not luck.

## 3b. Choosing the next game (owner, 2026-12-20)

Top-rated, best-looking games first, that run well here (CPU only) and, where possible,
can be played online by bots. Shortlist, best first: **0 A.D.** (fix the fight setup; own
servers), **Luanti + VoxeLibre** (own server), **Screeps** and **Battlesnake** online (bot
games; each online entry needs the owner's OK), **Lux AI S3** on Kaggle (owner's OK),
**Robocode Tank Royale** online leagues (owner's OK), **Wesnoth** (own server). Kaggle's
small built-in-bot games (ConnectX, Geese, RPS, Planet Wars) are quick test worlds only.

## 4. Sandbox and tooling gotchas

- Lint with the pinned ruff 0.15 (`uv.lock`), not a newer one; keep `Optional[...]`.
- `*.json` and results folders are gitignored: commit evidence with `git add -f`.
- Never patch the real `os.name` in tests (pathlib then builds `WindowsPath` and pytest
  ends early): patch the module's `os` with a `SimpleNamespace`.
- `nmmo` writes `./maps` into the current folder: run it from a temp dir and resolve
  `--out` to an absolute path first.
- Robocode jars come from Maven Central (sometimes 429: retry); never commit them
  (`devtools/robocode/fetch_lib.sh`).
- GitHub downloads are blocked here; PyPI, apt and Maven work.
- 4 CPUs, no GPU: run at most two heavy jobs at once; pick light games meanwhile.
- 0 A.D. probes start `pyrogenesis`; if the probe is killed by a timeout the engine keeps
  running (one leftover used 130 % CPU and made the test suite 3x slower). Check
  `pgrep -f pyrogenesis` after every probe and stop your own leftovers.
- The cloud sandbox may be reclaimed while the session is idle (e.g. between overnight
  check-ins): background jobs die with it. Split long runs into small resumable pieces
  (one seed or data size per run) and finish each piece inside a turn.
- `ruff format` changes a file's hash: freeze **after** formatting and re-check the
  design seeds if the hash changed.
- Kaggle engines (`kaggle-environments`): built-in agents use Python `random`; seed it
  per game for replays.
- Windows PC worker (2026-12-23): StarCraft II replays only play on the exact game build
  that made them, so sandbox (Linux 4.10) replays never open on the retail PC game: record
  new games live (`sc2_live.py`). A newer game build breaks burnysc2's ID tables
  (`KeyError` on step 1): run `python -m sc2.generate_ids` in the SC2 venv. The rest of the
  Windows first-run fixes are in `docs/windows-pc-worker.md` ("Windows worker gotchas").

## 5. Where things are

- Rules and connector: `CLAUDE.md`, `AGENTS.md`, `devtools/claude_connector/server.py`
  (`bot_tasks`, `bot_arena_run`, `factory_*`, `smartbase_*`).
- Bot task registry: `devtools/bot_arena/tasks.json`.
- Session handoff: `docs/claude-session-handoff.md`.
- Saved scripts: `devtools/sim_games/batch/README.md`, `devtools/ui_checks/README.md`.
- **ViZDoom play (2026-12-21): FAIL.** A 97%-accurate "where is the monster" model + a fixed turn/shoot rule got 5.75 kills vs spin-and-shoot 4.55 (needed +2.0; won 14/20 games). A great watch model does not make a strong player by itself: the rule only aims, it cannot manage ammo or threats behind. The Miniworld recipe works when "where is the target" is the whole task; for shooters add more inputs or learn the moves.
- **SuperTuxKart Kart Pilot (G02c, 2026-12-21): PASS** 3/6 unseen laps, mean progress 0.672 vs straight 0.189 (no rescue), after two failed tries (2/6 with rescues, 0/6). What made the difference: (1) a top-down **minimap** next to the 3D picture (the same reason CarRacing worked); (2) **mistakes injected while recording** (DART) so recovery is in the data from the first round, plus the countdown; (3) a **frozen pretrained encoder** + 4-frame memory; (4) the student chosen by a **short real drive** on validation tracks, not by picture accuracy. One round of data (20 laps, ~16k steps) was enough; no DAgger round was needed.

## AutoTeach training memory (2026-12-21)

Converting a full uint8 split to float32 adds four times its frame storage. Normalize stacked batches instead. Raw episodes still occupy RAM. The [AutoTeach Lite measurements](autoteach-lite.md) show that checking for identical consecutive frames reduced CPU replay time on repeated pairs but cost time on all-new frames. Keep that check opt-in and advance the temporal window even on a repeat.
Converting a full uint8 split to float32 adds four times its frame storage. Normalize stacked batches instead. Raw episodes still occupy RAM. The [AutoTeach Lite handoff](autoteach-lite.md) includes the offline timing probe and limits of synthetic evidence.
- **AutoTeach Lite compact batches (PR #194, verified 2026-12-23):** keeping frames uint8 and normalising per batch cut peak training memory by 36% (ViZDoom) and 41% (Luanti) with identical held-out scores and slightly faster training. Measure each mode in its own process; the gain grows with frame size. Watch for drift between `src/` and `versions/0.01/` copies (the packaged app imports the latter).
- **Reference audit (2026-12-23):** 27 approved packages, 23 games, 4 runnable. Bundle manifests from `train_from_sim` say `game_id: custom`, so game identity has to come from the catalog; provenance (job, revision, environment, resources) was never recorded. New trainings now write `training-provenance.v1`.
- **Game environments must live in `.dev-data/sims/`, never as links into the scratch area (2026-12-23).** `venv-metadrive` and `venv-stk` were symlinks into the session scratchpad; freeing disk space there deleted the real MetaDrive/Miniworld/ViZDoom/KAZ/Crafter environment. Rebuilt with `devtools/sim_games/setup.sh <game>` (+ CPU torch/torchvision) as real folders; the Kart Pilot re-drove snowmountain to the same 83.2 s lap. Before deleting anything in scratch, run `for l in .dev-data/sims/venv-*; do [ -L "$l" ] && readlink "$l"; done`.

- **Make every game replayable on its own (2026-12-23).** Battlesnake's baseline snakes run as long-lived servers with
  one `random.Random(port)` each, so a game's random moves depend on every earlier game in the run: a single logged
  final-test game can't be replayed exactly (the video session matched seed 10003 by re-running, others drift). Not a
  hashing issue (`MOVES` is a dict, its order is fixed). Rule for new tests: seed each opponent per game
  (`seed × k + game index`), so any one logged game can be re-run and filmed. Robocode battles have no seed at all:
  film "a new battle", never "the final battle".
- **The cloud sandbox can restart without warning (2026-12-23: twice in 20 minutes, ~17:35 and ~17:56 UTC, while a
  MetaDrive recording and a Commander training ran together).** Cause unknown (no OOM message; 15 GB RAM). Keep long work
  resumable: save per unit (per map, per game, per epoch), run one heavy job at a time here, resume from what is saved,
  and send GPU training to the Windows PC (`gpu_train`) instead of the 4-core sandbox.
- **The cloud sandbox is reclaimed when a turn ends (2026-12-23: every restart came right after a reply).** Background jobs do
  not survive between messages. Run long work inside one turn (start it in the background, poll with sleeps under 10 minutes),
  save per unit, or send it to the Windows PC queue.
- **MetaDrive DAgger round 1 barely moved the pilot (0.26 -> 0.28 route completion; straight 0.34).** The trainer kept the last
  epoch (0.63 check accuracy) instead of the best one (0.78): keep the best epoch next time before blaming the data.
- **The local Screeps server is not perfectly deterministic (2026-12-23).** Re-running final room 3002 with the same layout
  and frozen bots gave naive 5,708 (same as the log) but planner 9,338 (log: 9,344). Label such videos "a re-run", never
  "a replay", and print both numbers. Lux AI S3 and 0 A.D. replays did match their logs exactly.
- **Run the touched test files before merging, and read failures even when they look unrelated (2026-12-24).** A PC-kit
  test merged by the Windows worker failed on Linux (Windows drive letters via `Path`); I merged #249 before reading it.
  Fixed with `PureWindowsPath` (#250). Code shared by the PC and the sandbox must not depend on the host OS's path rules.
- **Warzone 2100 scripts share one global namespace with the engine (2026-12-24).** A constant named `FACTORY` silently
  stopped our AI from loading (the slot then plays with no AI, which looks like a normal loss). Prefix every global, and
  always check the log for "Unable to ready instance" before reading results.
- **Measure the baseline against the opponent before writing a rule that compares to it (2026-12-24, DareFightingICE).**
  The 2-rule probe beat the built-in MctsAi23i in 6/6 rounds, which made "beat MctsAi23i and the probe" impossible to
  pass. Rule v2 (before any final) makes the probe the main opponent.
- **Tune at the speed of the final (2026-12-24, DareFightingICE).** In fast mode the built-in MCTS AI thinks less and loses
  more: our fighter scored 10/12 vs it in fast mode but 3/6 at normal speed. Fast mode is fine for smoke tests, not for
  design numbers that decide a freeze.
- **A benchmark can saturate (2026-12-24, AutoTeach Lite on CarRacing).** All four architectures and the published
  student scored 0.575-0.584: with a fixed speed rule, "share of the track in 20 s" only checks that the car stays
  on the road. Before comparing models, check that a better model *can* score higher (headroom), e.g. by testing a
  stronger reference (the teacher reached 0.79) and making the task hard enough.
- **Do not run timed closed-loop tests in parallel with multi-threaded models.** Four CarRacing tests at once made
  the published student (4 torch threads) miss its decision deadline on the first step ("decision_too_slow",
  0.007). Run references alone, or pin each process to 1 thread.
- **Decision rate can matter more than architecture (2026-12-24, CarRacing at 60 km/h).** Four architectures that
  decided every 2nd step scored 0.32-0.34; the published one-frame student deciding every step scored 0.39. Compare
  architectures only at the same decision rate, and train on data that matches the test conditions (speed).
- **Check the teacher's ceiling before testing a better student (2026-12-24).** In imitation learning a student
  cannot beat its teacher. In CarRacing the single-frame student already equalled the teacher at 50, 55 and 60 km/h,
  so no architecture could win there. Measure "student vs teacher" first; test new architectures only where the
  student falls clearly short.

- **2026-12-24: test the real input path in a real window, not only with fake keyboards.** 33 unit tests passed, yet
  ▶ Play my game never pressed a key under Xvfb: `xdotool getactivewindow` needs a window manager. One run of
  `devtools/play/real_keys_check.py` in Flare found it in minutes.
- **2026-12-24: a learned mouse needs a dead zone.** Offsets stored as (v + 1) / 2 make "still" = 0.5; a model's
  0.51 is ~25 px per decision on a 1280-px screen. Found only by running the full chain in a real game window
  (`devtools/play/mmorpg_chain_check.py`), as were the Linux Space/Tab gaps.

## MMORPG chain (2026-12-25)
- **A good picture score can hide bad play.** 0.91 on held-out pictures, but only 7% of the player's enemies beaten. Always
  let the AI play a world that reacts before calling a training change better.
- **Rare taps come too late** unless the pictures just before the tap also count as examples (training only, never the check).
- **Give every output a fair weight.** The camera turn had a tenth of the weight, so the AI turned the wrong way.
- **Test the installed app with its own Python.** `win32api` was missing only there, and a silent fallback hid it.
- **Browser pages can open websockets to localhost.** Check Origin and Host, and never send saved keys to a page.

- **Count wobbles by how far the wheel swings, not by big single steps** (CarRacing v2, 2026-12-25). v2's wheel is capped
  at 0.05 a step, so counting steps >= 0.05 made it look 4x better than v1; counted by swing size it is 2x. When a
  controller has a limit, check that the measure doesn't sit exactly on that limit.

- **Windows: never let a thread wait in a read on stdin while another thread loads numpy or torch** (2026-12-25). The
  training process did (to notice when the app closes) and froze for ever on Windows; Linux was fine, so 1,147 local tests
  passed. It now looks into the pipe once a second (`PeekNamedPipe`). A run that takes 10 times its usual length is a
  hang until proven otherwise: every CI job and the self-test now have a time limit and say which step they are in.

## Luanti wood player (2026-12-25)
- **PASS, 18 of 20 new worlds** (walk and punch 1, random 0). Recipe: learned eyes (what and how far, per square of the
  picture) + a short fixed rule. The labels came for free from the game's own raycasts.
- Look at the film of every bad practice run before changing anything. Most "bad seeing" was something else: aiming at the
  rim of a stump, a see-through pocket bar, a key still pressed from the game before, a start inside a mountain.
- More rules are not better. "Stay away from cliffs" and "walk to the light" sounded clever and made it worse. Test every
  new rule on all practice worlds, and take it out again if it doesn't help.
- One mouse move per game picture: Luanti reads the pointer once per picture and moves sent faster are lost.
- Stone never cracks by hand, wood does: a cheap check that the "tree" is a tree.
- Write the rule for technical faults before the final test. The disk filled up in the middle of ours (films are about
  50 MB per run): check `df` first, and note and repeat only runs without a score.


- **Check that a baseline really acts before comparing with it** (2026-12-25, Mindustry). "random" crashed on every move for
  a day and looked like a weak opponent. Look at what a baseline did (blocks built, errors), not only at its score.
- **Look at the state of the lost games before adding features** (2026-12-25, Mindustry v7 to v11). Printing the unit's
  command, stack and plans showed three different ways to freeze (stack put straight back, old mining tile kept, waiting
  at a half-built block without copper). Fixing those raised the mean wave from 13.0 to 17.8; no new turret type was needed.
- **Learned eyes + a hand-written plan beat learning keys directly for 3D worlds** (2026-12-25, Luanti wood player: 18 of 20
  new worlds). A map of "what is where, how far" carries over to new worlds; the plan stays short and easy to fix. Recipe,
  files and traps: `docs/luanti-wood-task.md`, `devtools/luanti_wood/`.
- **Two sessions did the same job twice** (2026-12-25): the owner said "publish" to both, so both wrote a loader and a guide.
  Tell the other session what you are starting before you start it, not only when you need something.
- **Eleven practice tracks teach those tracks, not driving** (2026-12-25, TORCS v1: FAIL). No accident in 39 design races and
  faster than the best built-in driver there, yet it failed on 7 unseen tracks. Make hundreds of random practice levels when
  the game's levels are plain text, and give the driver everything that differs between levels (hills, banking, grip).
- **Count misses before the one final (TORCS, 2026-12-25):** a rule with "all 27" needs a miss rate far below 1 in 27. An average hides
  this; `devtools/torcs/verify.py` counts tracks. 24 check tracks looked fine, 700 showed 2-3 % misses.
- **Averaging the weights of several late practice rounds** gave a faster and safer driver than any single round.
- **Let the fixed code remember mistakes:** a driver without memory spins in the same corner every lap.
- **To find why a net is slow, set one learned number to zero at a time** and race again; it took one minute and found the cause.
- **TORCS v2 final (2026-12-26): FAIL, 26 of 27.** The missed track was one of the game's own; all 20 new generated ones were fine. We had checked 996
  generated tracks and too few hand-made ones. Check on every *kind* of test case, not only on many.
- **A fix must be tried on everything, not only on the bad cases:** the calm recovery repaired 6 bad tracks and first broke 14 others.
- **Veloren is playable without a graphics card:** 1 picture/s at full quality, 15/s with `devtools/veloren/low_graphics.py` (1280 x 720, 4 CPU cores).

## Walking from the picture alone (Veloren, 2026-12-26)

- **PASS, 20 of 20** (`docs/veloren-picture-walk-task.md`): ten teacher walks of 33 s were enough to learn one 350 m route from
  160 x 90 pictures at 10 a second, W and mouse only; hold-W and a fixed turn got 0 of 20.
- **First make the teacher reliable.** The game's own path finder sometimes stood still for minutes on a way it had just
  walked. Following the line of one good walk arrived every time. Test the teacher 3 times before recording.
- **Record mistakes and their repair:** every start a little wrong, and a push of the mouse every few seconds.
- **Put the character at the start with the server's own command** instead of walking back: faster, and no getting stuck.
- One route learned says nothing about other routes; see the checks after the final in the task page.
- **Mission Manager v1 (2026-12-26): networks that average the whole picture cannot walk.** MobileNetV3, MobileNetV3 + TCN
  and EfficientNet + LSTM all failed (0-8 % of missions) and got stuck 14-27 times per mission. Keeping a 3 x 3 map of the
  picture instead of one global average (plus bigger pictures and two rounds of lessons from the student's own mistakes)
  took MobileNetV3 to 80 % on fight and travel check worlds. For anything that must go *somewhere*, keep where things are.
- **Check label alignment for events:** an event of a step shows in the picture after the step. Training on the picture
  before it gave F1 0.11; aligned, the same network got 0.78 on new worlds.
- **Do not train while the app's own test runs:** the "Quick" plan's 15-minute limit stopped an app test that shared the
  processor with another training (correctly, nothing was saved). Pause other work (kill -STOP / -CONT) for app tests.
- **Luanti shooter (2026-12-26): it could see, but not find the way.** 12 of 12 practice games with an enemy down, then 11 of 20 on new
  maps (14 needed): not passed. The practice maps were short; Medieval Town has long, winding ways. Practise on maps as hard as the test.
- **A stupid player can look better in one number.** The colour-blind twin reached 14 of 20 by shooting everybody, 118 friends included.
  Always write down what it costs, not only what it wins.


## Labels from a running game: check time, turning and what is left (Xonotic, 2026-12-26)
- **A picture is older than you think.** Filming a window at the 10 pictures a second that we play with held frames back:
  0.24 s old, so every box was beside its fighter and the first eyes learned from wrong lessons. Film at 60, use only the
  newest picture (about 0.05 s), and measure the age from the recording (`learn.py delay_of`: where is the team colour?).
- **A safety timer also stops your own measurement.** Ours lets go of all keys after 0.4 s; the turning speed was measured
  over 0.8 s, came out 5 times too low, and the player then turned 5 times too fast and swung to and fro (90% of steps).
  Repeat the order while measuring, then check that the result is right, and refuse to play if it is not.
- **Count what is left after filtering, before training.** "No pictures while turning" sounded careful and removed 95 of
  100 fighters, because the player turns exactly when it sees one. A check with 3 enemies in it says nothing.
- **An estimate from swinging data can be wrong:** compare the asked with the real turning in the game's own log instead.
- **On Windows `time.monotonic` moves in 16 ms steps**; use `time.perf_counter` for anything about one picture.
- **QuakeC calls take at most 8 values;** the rest is silently dropped (our kills and damage were always 0).
- **An interrupted final test can go on fairly** if the rule for it is written first: same frozen network, finished runs
  count, a fault in our own run counts against us (`docs/veloren-picture-walk-task.md`).


## Walking student in Luanti: check the decision rate first (2026-12-26)
- **A live student must run at its trained rate.** With torch using every core, the Luanti walking student fought the
  other training job and the lesson recorder fell to about **1 decision a second instead of 10** (131 pictures in 120 s).
  With `torch.set_num_threads(1)` one decision takes 7 ms. The same DAgger recording went from **4 of 62** walks reaching
  the marker to **52 of 59**. Walk traces now record the decision count; look at it before judging any live result.
- **Copying only good walks is not enough.** Round 1 learned from 57 perfect teacher walks and reached **0 of 10** check
  worlds (closest 15 m): once it drifts it is somewhere it never saw. DAgger (the student drives half the time, the
  teacher labels every step) is the fix being tried in round 2.
- **Check the lessons before blaming the network:** `devtools/learning_lab/inspect_recordings.py` found all 68 round-1
  lessons clean (no black, frozen or one-action walks).

## AI provider model names expire: never hard-code them (2026-12-26)
- **What happened:** the AI chat used fixed names. `gemini-2.0-flash` (launcher) and `gemini-1.5-flash` (app) were shut
  down by Google on 2026-06-01, so the Gemini chat, the launcher's default, quietly stopped working for months; OpenAI
  shuts down `gpt-4o` / `gpt-4o-mini` on 2027-01-14. An outside email about the OpenAI names was what found it.
- **Rule now (owner):** no model versions in the code. Gemini uses Google's moving alias `gemini-flash-latest`; OpenAI
  asks `GET /v1/models` with the player's key and takes the newest general chat model; OllaBridge uses the first model
  its server lists. A plain-name override (`OPENAI_MODEL`, `GEMINI_MODEL`, `OLLABRIDGE_MODEL`) always wins, and a
  fallback name is used only when a list cannot be read. Tests fail if a shut-down name comes back.
- **Newer models changed their parameters:** `temperature` is refused by OpenAI's GPT-6 family except at
  `reasoning_effort: "none"`; the chat sends `reasoning_effort: "none"` and asks again without it if a model refuses it.
- **Keys never go in URLs:** the Rust Gemini call had `?key=` in the address (it can end up in logs and error texts);
  it now uses the `x-goog-api-key` header like the launcher.
- **Before trusting an outside claim, check the provider's own deprecation page.** This one was right, and the code
  had moved since it was written (the OpenAI call was no longer in the file it named).

## Visual control and DAgger

- Keep the student's visual memory running when the teacher takes over. A
  mixed MissionWorld regression episode previously showed the model 52 of 90
  frames. Tick cooldowns with the command that actually ran.
- Remember where items were before the avatar covered them. In the fixed
  MissionWorld renderer this saved 52.6% of actions across 59 matched farming
  successes versus probing after each move. [Protocol and limits](visual-control.md).

## Names of dev files are shared by all tests (2026-12-26)
- `devtools/explore/record.py` made a Xonotic test fail in CI: tests put their tool folder on `sys.path`, so two files
  with one name (`record.py`) hide each other when the whole suite runs. The new test alone passed. Give new dev modules
  a name no other folder has (`maze_record.py`), and run the older tests that import a file of the same name.

### Exploration engine, first weeks of evidence (2026-12-26)
- **More correction rounds do not rescue a player without memory.** Three DAgger rounds of the open-country walker gave
  0 of 10, 1 of 30, 0 of 30. Stop after a round that does not beat the one before, and change the design.
- **Take training pictures where the player will really stand.** Eyes trained up to 0.4 m off the middle read a wall
  0.3 m away as 1.1 m; the player then pressed itself against walls. Pictures from wall to wall fixed it (0.96 m off
  the middle to 0.18 m).
- **Do not judge "did I move?" from far distances.** A guess of 6 m is easily 1 m wrong; the player had walked 2 m and
  believed the way was shut, and its map split.
- **A goal picture must be a picture the player never sees again** in the test, or the test only checks equality.
- **Exact labels:** game positions arrive up to 0.1 s late (40 cm at walking speed). Put the player on exact spots and
  take the picture there instead of labelling while it moves.


## Explore engine: map, memory and fair comparisons (2026-12-27)
- **A baseline can fail because of us.** The old method started while the game still showed an empty screen; the explorer had waited. The
  video session saw it on film, not in the numbers. Start every player's clock when the picture is there, and watch one film of each
  baseline before you trust its score. (Repeated fairly it was still 0 of 10, but only the repeat proves that.)
- **Recognising a place by what changes is cheating by accident.** Two visits to the same place seconds apart show the same clouds. Visit all places
  once, then come back for the second round. Look at a sheet of the recorded pictures before recording seventy worlds.
- **A correction must be remembered.** The player noticed that a lookalike had fooled it, corrected its map and was fooled again, in a circle.
  Keep a list of what fooled it.
- **Easy tests hide the difference.** Without its map the same AI reached the first five mazes too; on ten fresh ones it was 5 of 10 against 10 of 10.
  Compare on the same fresh mazes, and on enough of them.
- **Dry-run the final script on a practice maze.** Ours stopped at once: the frozen copy missed a helper file.
- **Keep other heavy jobs away from a timed final.** The player must decide 10 times a second; a training beside it can take that away.
- **Look at what the network gets wrong before changing it.** Outdoors half of the closed ways were called open. The pictures showed why in a
  minute: the step was below the edge of the picture, and the label came from a spot beside the player. No bigger network fixes that.
- **Compare with the lazy answer.** "87% right" sounds good until you see that always saying "open" is right in 83%.
- **Check labels against pictures before the first training, not after two.** A sheet of 40 pictures with their labels shows in a minute that open
  snow is marked "closed" (our height map simply ended there). It cost two recordings. Unknown is not the same as closed: leave it out.
- **A chain of jobs must check its input.** The recorder crashed and the training happily started with 43 of 60 worlds. Count first.
- **A second home needs a second test.** The app's exact copy of the maze player lost one of its first two games. Ten more on a quiet PC: 10 of 10.
  Two games say nothing; write how many you need before playing them.
- **Test the test.** A health bar read 29 % where the truth was 20 %. The reader was right: our helper waited until it saw enough red, and the
  hero healed meanwhile. Take the truth and the picture at the same moment.
- **People draw boxes around frames.** A golden frame is as bright as a full bar. Find the coloured part inside the box yourself.
- **The screen check found what the tests could not:** a new function had the same name as an old one and silently replaced it.

## Consoles and capture cards (2026-12-27)
- **Open a device by its name, never by its number.** On the owner's PC number 0 is the webcam and 1 is the Elgato. Numbers move when something is
  plugged in, and Windows' two camera systems count differently, so a "second try" with the other one can open the webcam.
- **Check that the shipped app brings what the code needs.** Card names came from a package that no installer had. Every test passed, because
  they all used pretend names.
- **"Local" gateway does not mean local model.** OllaBridge Local linked to the Cloud lists online models too. Ask where the chosen model runs
  before the first picture, and ask the player.
- **One app at a time.** The card may be held by Elgato's own app. Reading that app's window is a second way that needs no closing.
- **Links die too.** One of the help links jumped nowhere: the maker had renamed that part of the page. Check the target, not only "200 OK".

## Fair duels, safe merges (2026-12-27)
- **Swap the sides before you believe a win.** Our Naev pilot won 16 of 16. With the sides swapped the other pilot won 10 of 12: the game gave
  each faction its own hidden engine and hull. Print what both ships really carry, and let a copy fight itself: it must end even.
- **Look at the opponent too.** Two of the game's cautious pilots never finish a duel. Try several and test against the hardest one.
- **A regression test must fail on the old code.** Ours passed there twice, once because our own fake answer crashed the old reader.
  Run it against the old file before you write "fixed".
- **"No check is running" is not "all tests passed".** The big tests start only after the quick ones, so a merge script saw green too early.
  `devtools/release/merge_when_green.sh` now waits for all six test runs by name.
- **Long trainings run from their own copy** (`git archive <branch> <folder> | tar -x -C <copy>`). Changing the branch took the files away from a
  running one.
- **Tests must clean up what they load.** Several folders here have a `train.py`. A leftover module or search path breaks a test far away.
- **Evidence in JSON needs `git add -f`.** `.gitignore` skips `*.json`; a published result had no files behind it.

## Watch before you train (2026-12-27)
- **Look at the worst case first.** Our penguin practised 40 minutes and caught almost nothing on some courses. Two minutes of pictures showed
  why: it had fallen off the track and slid through empty white. Practice cannot fix what the player cannot see or press.
- **Say openly when a rule needs a new key**, before the final, for every player, and leave the bar to pass where it was.
- **Read a page after rebuilding it.** The roadmap builder wrote the home page from its own template and lost a button that was added by hand.
  Put such things into the builder, with a test that a rebuild gives the page on disk.

## PS5 on the PC: capture card, Remote Play, controller (2026-12-27)

- **PS Remote Play 9.5.1 crashed right after the login, 18 or more times** (`runtime.dll+0x1`, access violation, always the same place). Pausing Nahimic did not help. With the drivers
  **Oculus virtual gamepad** (`Oculus_ViGEmBus`) and **Interception** (`keyboard.sys`, `mouse.sys`) both off after a restart it stayed open for more than 3 minutes. Which of the two it was is not
  known, and a connection to the PS5 was not confirmed yet. **Our own installer installs Interception**: if it turns out to be the one, the app needs a switch to remove it.
- `Disable-PnpDevice` for the Oculus driver only works after a restart and does not say so; `pnputil /disable-device` does. Never delete Interception's files by hand, the keyboard and mouse run
  through them: `install-interception.exe /uninstall`, then restart.
- A DualSense with a cable: Windows' joystick functions gave a frozen middle position. `devtools/windows_pc/gamepad_read.py` reads its own signal, 250 a second, also while Remote Play is open.
- A capture card must be opened by its **name** (`devtools/windows_pc/capture_card.py`): number 0 was the webcam, and without `pygrabber` the app cannot tell them apart. Only one program at a
  time can use the card (Elgato 4K Capture Utility keeps it).
- `devtools/windows_pc/crash_modules.py` shows which other companies' files were inside a crashed program.

## Outdoor explorer safety

- **Test two missing signals together.** In a synthetic walk, hiding both the walking keys and health bar triggered rock recovery.
  Pause first and drop the pending obstacle label. White digits printed on the bar cut it: "read up to the first gap" was too low in 1,005 of 1,500
  made-up bars, which would hide a real loss. Test a reader with the digits on. One stray coloured pixel at the far end of a synthetic 20% bar could also read as 100%.
  See [the explorer regressions](../tests/test_outdoor_drive.py) and [the crop tests](../tests/test_outdoor_explore.py).
- **Count wrong decisions even inside a five-point error margin.** A synthetic 28.5% bar plus one nearby pixel read 31%,
  crossing the stop threshold. RapidOCR also skipped all eight tiny 9-pixel bars in one synthetic check.
  Compare [coverage and threshold errors](../devtools/outdoor_map/HEALTH_REVIEW.md) on the same human labels.

- **"Cannot read it" is not "stop" when stopping is the danger** (2026-12-27, first live hit): 28 of 28 made-up chases passed because the made-up bar
  was always readable. In the game it was not, and the character stood still beside the enemy. Give every sensor a made-up failure in the chase tests.
- **Keep the compass goal, recompute the keys.** After a right turn the camera faced east but the driver kept D down.
  Correcting that cut non-W commands from 45 to 10 out of 667. Early road hints did not improve coverage in the
  [paired practice trial](../devtools/outdoor_map/checks/ROAD_TRIAL.md).
- **Judge the detector on independent frames.** A meeting begins after an alert, so its thumbnails alone cannot
  measure missed enemy bars. Keep [time-based samples and human answers](../devtools/meeting_review/QUICK_START.md)
  separate from encounter reviews. Count changes of direction at a fork separately from actual climbs.



## A warning that comes in time does not have to help (Genshin way eyes, 2026-12-28)
The picture check "is this way closed?" passed its test (77 % found, 4 % false) and had warned before 51 of 55 climbs in saved runs. In the
first fair pair she climbed 21 times with it and 6 times without. Saved runs show what a detector says to a walker who ignores it. Whether it
helps shows only when she listens, with and without, from the same start. So: play pairs early, before building more on top of a detector.

## Cliff eyes in Luanti (2026-12-28, `devtools/edge_eyes/`)

- **The view matters more than the net.** Through her own eyes 73 % of the edges were found, a much larger depth model stopped at the same number; with the camera behind her 84 %. When two very different nets stop at the same place, change the picture.
- **Do not aim close to the limit of a rule.** Aimed at 8 % false alarms on ten worlds, the test gave 10.1 % where 10 % was allowed: not passed. Worlds differ from 6 to 26 %; use twenty or more to set a limit, and leave room.
- **Write down when a one-time test may be played** (here 83 % and 92 % on the choosing worlds). The second attempt stayed below it, and the test worlds are still unseen.
- **Keep the true ground beside the pictures.** Two labels that looked wrong were right; without the heights they would have been "corrected".
- **A pass on pictures is not help while walking.** The obstacle eyes passed on Genshin pictures and still made walking worse in the one complete pair (21 climbs against 6). Test the walk too.
- Recording into memory (`/dev/shm`) saves a full disk, but a restart of the container empties it.

## Paths, chests and fights in Genshin practice worlds (2026-12-28)

- **Her own arrow cut the path in two.** The player's arrow covers the path in the middle of the small map. The path finder started from whichever half was nearer, so she turned round again and again. Let the path run on under the arrow.
- **Eight directions are fine for exploring, not for following something.** Towards a chest or along a path they lead round in circles. Use the exact angle there. A marker that stops at the side of the screen says "further round", not where.
- **Count a win only when something was hit.** She ran past the enemy, lost sight of it and called that "won". In practice no counted win was a beaten enemy, and she learned that fights cost nothing. Now she looks round for it.
- **Safety last in the chain, not first.** The path line overruled the wish to keep away from a strong enemy, and she walked into it. Whatever is added later must ask the enemy check again.
- **Put everything into one practice world.** Paths, chests and fights each worked alone; the mistakes showed when all of them ran together (`checks/modes_compare.py`).

## A warning that comes in time does not have to help (Genshin way eyes, 2026-12-28)
The picture check "is this way closed?" passed its test (77 % found, 4 % false) and had warned before 51 of 55 climbs in saved runs. In the
first fair pair she climbed 21 times with it and 6 times without. Saved runs show what a detector says to a walker who ignores it. Whether it
helps shows only when she listens, with and without, from the same start. So: play pairs early, before building more on top of a detector.

## From a planner that passed to a walker that arrives (farming, 2026-12-28)
- The planner's own test passed, and the first rounds in the walker still missed most things. The walker added its own habits: it walks 3 seconds after each camera turn (circles round a
  near thing), never turns straight back, and cuts corners into rocks. Test a part again inside the whole.
- **Two guesses at the cause changed nothing; printing the reason for each refusal showed it in one run.** Print first.
- One list for "wall" and "she fell here" was too coarse: one may be walked along, the other never. Say which is which when it is written down.

## She knew the wall and walked into it again (corners, 2026-12-28)
Made-up lands with seven long walls of rock, four minutes each. About 4 of 10 hits were at a place and in a direction already known as a wall.
- **Not helpful:** joining nearby walls into one mountain side (367 new squares against 379, 149 hits against 137), and forgetting a bad direction 12 pixels on (278 against 379).
- **Helpful:** three bumps or climbs at one place in 20 s, then out along her own trail, and the path that led there is dropped. Twelve new lands, played once: 643 new squares against
  590, 137 hits against 194; better in 6, worse in 1, the same in 5 (numbers (`repo-archive/docs/outdoor-corner-results/worlds-511-522.jsonl` on Hugging Face), `outdoor_map/checks/corner_compare.py`). Practice only.
- It does not see a mountain before she touches it. That needs a goal from the big map or eyes that passed their check.
- **Test an improvement on fresh worlds before believing it (2026-12-28).** Looking further ahead when choosing a way: 8 building worlds said fewer sharp turns and half the time stuck; 12 fresh
  worlds (531-542, once) said nothing changed (228 against 232 new squares, 152 against 150 sharp turns, 182 against 184 s stuck). Dropped.
- **Every loop that gets her out of trouble needs an end.** The level-up hunt let go of a wall 21 times in 4 minutes and looked for enemies twice. After three times it now hands over to the
  explorer, and it writes down the readings, because so many walls in a row may also be a wrong reading.
- **When a warning gets heavier, check what it now outweighs (2026-12-28).** "Perhaps a wall" went from 1 to 10 points in choosing a way; a place where she had really fallen counted 5. With
  warnings all round she would have gone there. Known falls and enemies now always count more than a doubt.

## Walking a drawn line in practice (2026-12-28)

- **Remember where a direction failed.** A rock blocked one westward step, but a lasting penalty made west less attractive everywhere. Keeping the wall at its location and limiting the extra penalty to the current decision fixed all three reproduced timeouts. [24 of 24 building worlds passed](../devtools/outdoor_map/checks/ROUTE_WALK.md). The final is still pending.

- **"It worked" needs a look (2026-12-28).** The third try for a new place always answered "walking", without looking, and a jump was noted after 15 seconds even when nothing had happened. A new area is noted
  now only after she was seen there twice, and every failure has its own word (`statue.CODES`).
- **Copies of one search drift apart.** The waypoint search was opened up to x = 1200, the three copies of the statue search stayed at 940 with a guessed icon middle. On 400 made-up maps they missed 95 statues
  and clicked up to 10 pixels beside the others. One shared `statue.find` measures the icon; the 95 are written down for a person to look at, not clicked yet.
- **No new place means stop.** After three failed jumps the loop went on hunting in the empty place for 30 minutes.

## Football played by a neural network (2026-12-29, `docs/gfootball-neural-task.md`)

- PASS: an MLP on the game's 115 numbers + held keys, copied from the hand-written v6 and improved with 4 DAgger rounds,
  won 19/20 vs easy and +33 vs medium on new seeds, about as good as v6 (+44 vs +47 on medium + hard). Not better.
- The plain copy (85 % of steps agree with v6) played clearly worse than v6 (medium 3-3-14 while collecting). DAgger was
  what made it work: each round the network plays, the teacher labels its own mistakes.
- PPO from the copy, on CPU, 30 iterations of 4-8 matches: worse or no gain twice. Small batches of full matches are too
  noisy for this game; a learned player that beats v6 needs much more practice (GPU or many hours) or self-play.
- Judge stages on validation seeds of their own; 10 matches per level swing by 10+ goals.

## Small students (2026-12-29)
- One small network with ONE look, taught on 110 walked Luanti worlds, passed its one test (76 % of the closed ways found, 7 % false alarms, 4.5 ms). More lessons did what a second network did before. Rule and numbers: `devtools/nav_data/STUDENT_1.md`.
- A student cannot copy what it is not shown: turns made from the map were not learned from the camera picture (the PC's walking student was worse than never turning).
- File names like `practice.py` or `bench.py` exist twice; in the full test run the wrong one is loaded. Give new files a name of their own, or test them in a Python of their own.

## A test must also be able to say "I can't tell" (2026-12-29)
- Before you trust a comparison, feed it two versions that do nothing. Ours passed them: "no rocks in both" counted as better.
- Ask for a least amount of evidence, count a tie as a tie, and give three answers: passed, failed, cannot be said.
- Check a limit on the exact number, not the rounded one: 69.97 % reads 70.0 %. Found in three of our tests; no past result changes that we know of.

## Release check, 2026-12-29 (issue #477)
- **A choice in the app must do something.** "Action space: Combat" was never sent to the trainer, and the recorder saved only W, A, S and D. A new block of 40 keys is now always recorded, last in each row, so older recordings and models keep working.
- **Stop must let go of keys.** The bot now watches the stop file; before, it was ended while keys were still held down.
- **Don't ask for an exact patch version from two different servers.** PyPI had torchvision 0.29.2, the graphics-card pages only 0.29.1.

## Survival at low health

Check health before deciding whether a threat is close. A distant bar blocked recovery while the explorer still walked at 9% HP. Verify healing on the injured slot across switches and count handoffs separately. [Replaying the same 560 cases](unified-survival-engine.md#offline-p0-replay) cut new falls from three to zero, with handoffs up from 58 to 136.

## Trigger Rally on Warm Up

- Changing when a car gets knocked off course tests recovery on that road.
  The neural player, its teacher and a simple steering rule all finished
  10/10. Compare on entire unseen stages before claiming the player learned
  to drive new roads.
- Keep one complete trajectory with the frozen result. The factory can
  make a labelled replay without reusing the spent comparison schedules.

## Verify the download, 31 December 2026

- A player can work inside a repository because it imports files missing from the ZIP. Run a downloaded copy in a fresh environment. The [Crafter release](playable-model-factory.md) completed two demo worlds in 15 and 33 actions.
- Pin the whole revision. Identical weights can have different action rules or test reports. Match both videos to the exact player and give the Short its own captions.

## MissionWorld action heads (2026-12-31)

- [Sharing passed the speed and ranking checks but failed in play](mission-experts.md).
  The three players completed 84, 99 and 71 of 180 missions, below archived
  v2 at 105. Computing all three answers used 36.4% of the time of three
  separate networks. One mission was slightly slower than v2.
- Check **when the lesson should end**. Of 5,400 initial travel frames,
  3,929 came after the last flag. The [follow-up](mission-active-results.md)
  kept winning steps and padded short clips. Removing 11,828 post-goal
  labels improved travel by 22, 6 and 2 wins on the same recordings.
  Farming fell by 4, 14 and 27 wins. Check each skill and seed separately.
  The stronger total against v2 did not satisfy the per-mission rule.

## Dreaming players and old knowledge (SuperTux, Speed Dreams, 2027-01-02)

- **A better forecast is not a better player** (`docs/supertux-player.md`). Enemy error 0.66 to 0.17 pixels, levels finished 6, 5, 7 of 84.
  Measure the forecast where it decides (just before losing), not on average. First compare with the planner on a real copy of the
  game: it tells which half is weak, planning or imagining.
- **Set the number of rounds before you start.** Two rounds without a clear gain, then write it up and go on.
- **One try on 84 levels is noisy:** differences under about 7 levels or 8 points of the way cannot be told from luck.
- **Old knowledge starts worst and may learn faster** (`docs/speed-dreams-task.md`): TORCS weights lost every check race at first, then needed
  about half the rounds of a silent start. One run each, so a hint. Control to add: the same numbers shuffled.
- **Check that the game ran the race you asked for.** A wrong path in `version.xml` made Speed Dreams run its standard race; the times looked fine.
- **Two learners on the same processor cores are many times slower than one after the other.** Give each its own cores (`taskset`).
- **Ask what else the game draws by chance.** Speed Dreams picks the temperature from the start second and the month: one driver, one track, 253 s,
  278 s or not finished. Repeat a few races before the rule is fixed, then practise and test over that chance (or fix it with `--norandom`).
- **Look at what is missing before you tune (Hedgewars).** Our player imagined its shots exactly, and five versions still won one game in
  three. Only then did we count that 57 % of its turns had no shot at all. Count that first: how often is there a good move to choose from?
- **Shuffled numbers are a cheap, honest control.** Start from old knowledge, from nothing, and from the old numbers shuffled. Only the real
  knowledge won all check tracks in Speed Dreams, so it was not luck with the starting numbers.

## Test the update, not only the fresh install (2027-01-02)
Every check was green, yet a player who updated kept running the older version's Python code: the app unpacks Python
once and never replaced it, and our own code lies inside. The installer test always started on an empty machine. Now CI
also installs the new version over the last public one and compares the running code with the commit
(`scripts/installed_code_check.py`). A repair button that reports success must check that it changed something.
