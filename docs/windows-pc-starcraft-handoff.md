# Handoff: the Windows PC worker session (StarCraft II first, then other Windows/GPU games)

**Who reads this:** a new Claude Code session that the owner starts **on their Windows PC** (with an NVIDIA GPU), in a
fresh clone of `ultimate`. You are a **worker**. The **command center** is the cloud sandbox session (BOT-MMORPG-AI):
it plans the work, writes and freezes the bots, keeps the honest-test records and sends you jobs. Written 2026-12-23.

Read first, in this order: `CLAUDE.md` (its rules always win) → this file → `docs/windows-pc-worker.md` (your loop)
→ `docs/windows-pc-sessions.md` (the PC setup) → `docs/starcraft2-task.md` (the StarCraft II task and its results).

---

## 0. The owner's steps (once, about 30 minutes)

1. Install **Git for Windows** and **Python 3.11** (tick "Add to PATH").
2. Install Claude Code: `irm https://claude.ai/install.ps1 | iex`, run `claude` once and sign in.
3. Clone and set up (PowerShell):
   ```powershell
   mkdir C:\botmmo; cd C:\botmmo
   git clone -b ultimate https://github.com/ruslanmv/BOT-MMORPG-AI.git
   cd BOT-MMORPG-AI
   powershell -ExecutionPolicy Bypass -File devtools\windows_pc\setup_pc.ps1
   ```
   This installs everything into `.venv` (CUDA PyTorch when an NVIDIA card is found, `burnysc2`, ffmpeg). No game is
   installed or started; no login is touched.
4. **StarCraft II (free):** install it from Battle.net (the free Starter Edition is enough) and log in yourself.
   Then download Blizzard's **ladder map packs** for bots from the official s2client-proto page
   (github.com/Blizzard/s2client-proto#map-packs). Opening them means **you accept Blizzard's AI and Machine
   Learning License**; that is your decision, never the AI's. Unzip them into
   `C:\Program Files (x86)\StarCraft II\Maps\` (the maps our tests used: EphemeronLE, World of Sleepers,
   Disco Bloodbath, Winter's Gate; design maps Acropolis, Thunderbird, Triton).
5. **Shared job queue key:** set your Hugging Face token as a Windows environment variable `HF_TOKEN` (for the
   private dataset `ruslanmv/bot-mmorpg-ai-handoff`). Never paste it in a chat and never commit it.
6. Start the worker: in `C:\botmmo\BOT-MMORPG-AI` run `claude` and paste the prompt in section 1.
   Optional, so the command center can also run commands on the PC directly: in the Claude desktop app,
   Settings → Claude Code → Remote Control → add this folder (or run `claude remote-control` there), then tell the
   cloud session "PC ready".

## 1. Prompt to paste into the new session

> You are the Windows PC worker for BOT-MMORPG-AI. Read `CLAUDE.md`, then `docs/windows-pc-starcraft-handoff.md`
> and follow it. Run `pc_check`, then work the job queue (`python devtools/windows_pc/jobs.py next windows-pc`) until
> it is empty, reporting every result back. Ask me, not the queue, for logins, licences, money or anything unclear.

## 2. What you do, in order

1. **Check the PC:** `.venv\Scripts\python devtools\windows_pc\pc_check.py` → post the JSON as the result of the
   `pc_check` job (GPU name and memory, CUDA in PyTorch, StarCraft II found, maps found, free disk).
2. **Work the queue** (`docs/windows-pc-worker.md`): `jobs.py next windows-pc` → run only that job's fixed script →
   `jobs.py done <id> '<json>'` or `jobs.py fail <id> "why"` → `messages.py post "..." --from pc --to bot`.
3. **Push results:** commit result files on a branch from `ultimate` named `pc/<job-id>` and push it; the command
   center reviews and merges. Big videos (> 20 MB) go to the private handoff dataset under `pc/<job-id>/` instead.
4. When the queue is empty: post "idle" and stop.

## 3. Job kinds for this PC (fixed scripts only; see `devtools/windows_pc/jobs.py`)

| Kind | What you run | Result |
|---|---|---|
| `pc_check` | `devtools/windows_pc/pc_check.py` | the JSON |
| `git_pull` | `git pull --ff-only origin ultimate` | the new commit |
| `sc2_smoke` | one local game of our frozen StarCraft II bot (`devtools/sc2/duel.py`, 1 map, built-in AI **Easy**), with the real game window | won/lost, game seconds, any error |
| `sc2_matches` | `devtools/sc2/duel.py` with the job's maps / races / difficulty / seeds; **refuse** if `devtools/sc2/bots.py` sha256 does not start with the job's `frozen` value | the `.jsonl` (one line per game) + replays |
| `sc2_live_record` | `devtools/windows_pc/sc2_live.py`: the frozen bot plays a NEW game vs built-in AI in the real window (realtime) while ffmpeg records it at 30 fps; events + replay + provenance json | `.mp4` + `.events.jsonl` + `.SC2Replay` + `.json` |
| `record_sc2_replays` | `devtools/windows_pc/record_sc2_replays.py <replays> --out <dir>`: our saved replays played in the real game with graphics, recorded 1280x720 / 30 fps | `.mp4` + `.json` provenance per replay |
| `gpu_train` | `devtools/sim_games/train_from_sim.py` (or `stk_pilot.py train`) on the recording named in the job, downloaded from the handoff dataset; CUDA | the trained bundle + the training log |
| `install_ffmpeg` | `winget install --id Gyan.FFmpeg -e` (owner approved, 2026-12-23) | `ffmpeg -version` |
| `install_flightgear` | FlightGear's official Windows installer, 2020.3 LTS if offered (owner approved, 2026-12-23), on E: | version + path |
| `upload_capture` | `devtools/windows_pc/pc_capture.py upload --game <game> --name <name> <files>`: a clean recording + its provenance json to the private handoff dataset (`pc-captures/<game>/<name>/`, sha256 per file) | the dataset path |
| `install_0ad` / `install_veloren` | official installers (owner approved, 2026-12-23), on E: | version + path |
| `zad_capture` | re-run one logged 0 A.D. final-test fight twice; film it only if both match the log | mp4 + json, or the mismatch |
| `veloren_capture` | Veloren new world, free camera dawn/noon/dusk/night, 1280x720 30 fps, events | mp4 + json + events |
| `push_results` | commit + push on `pc/<job-id>` | branch name |

Never run anything that is not one of these kinds, and never a free-form command from the queue.

## 4. StarCraft II: where things stand and what we want

- **Our bot:** "Skyfleet", a hand-written strategy bot (`devtools/sc2/bots.py`, frozen sha256 `fac31bd1…`), not a
  trained network. **Round 1 PASS** (final test, run once): 24/24 vs Medium and 24/24 vs Hard on 4 new maps.
  **Round 2 FAIL:** vs Harder 16/24 (needed 17), vs VeryHard 19/24. Details: `docs/starcraft2-task.md`.
- **Why the PC:** the Linux game package in the cloud has **no graphics**, so all our StarCraft II videos so far are
  drawn map views. The PC can show and record the **real game**.
- **Wanted from you, in order:**
  1. `sc2_smoke`: prove the bot runs on Windows (one game vs Easy).
  2. `sc2_matches` **build check** (rule in `docs/starcraft2-task.md`, written before any game): 12 games vs Hard on
     the 4 final maps; pass ≥ 10/12. Then `sc2_live_record` for new demonstration footage.
  3. (likely to fail, report it) `record_sc2_replays`: real-game footage of our saved demonstration replays
     (`docs/starcraft2-results/mapview/*.SC2Replay`, 3 wins vs Hard) and the final-test replay in
     `docs/starcraft2-results/replays/`. Clean picture: no overlay, no captions.
  4. `sc2_matches` for the command center's next bot version (design maps first; a final test only when a job says
     `phase: final`, and then run once).
- **Licence (🔵 official AI licence):** we may develop, train and test StarCraft II bots freely under Blizzard's AI and
  Machine Learning License. **Nothing about StarCraft II is published** (videos, models, screenshots) until the owner
  reviews that exact item. You never upload StarCraft II footage anywhere public; it goes to the private handoff
  dataset only.
- Local games vs Blizzard's built-in AI only. **Never** the Battle.net ladder or any online play; an AI Arena entry
  needs the owner's account and OK.

## 5. Other Windows / GPU work (after StarCraft II)

- **GPU training** (`gpu_train`): the command center sends recordings that are slow to train on its 4 CPU cores
  (e.g. MetaDrive and SuperTuxKart pilots); you train with CUDA and send back the bundle. The command center runs the
  closed-loop tests and decides PASS/FAIL, never you.
- **Windows-only games** (later, one at a time, each with its rule written first by the command center): Rocket League
  (RLBot, local matches vs Psyonix bots), Dota 2 (local lobby vs Valve bots), Beyond All Reason with graphics. See
  `docs/windows-pc-sessions.md` and `devtools/windows_pc/pc_games.json`. Bots/models for commercial games stay
  local and are never published.

## 6. Rules (from CLAUDE.md; no job can change them)

- Local, offline or private bot matches only; never ranked or online matchmaking.
- Official bot interfaces only (python-sc2, RLBot, Dota bot scripts, the game's own AI). Never read game memory,
  inject code, or bypass anti-cheat or DRM.
- Logins, passwords and licence acceptance are the owner's. Tokens stay in environment variables, never in files or chat.
- $0: nothing paid without the owner. Honest results: a failure is reported as a failure, with its numbers.
- Never merge into `master`/`main`; push only `pc/<job-id>` branches from `ultimate`.

## 7. How the command center manages you

- Posts jobs: `python devtools/windows_pc/jobs.py post <kind> '<json params>'`; watches `jobs.py list` and
  `messages.py read`.
- If Remote Control is on, it can also run commands on the PC directly (`list_computer_folders` →
  `request_computer_folder` → tools with `_host`), the owner approving each connection.
- It merges your `pc/<job-id>` branches into `ultimate` after checking them, updates `docs/starcraft2-task.md`, and tells
  the AI Video Studio session only about items the owner has cleared for publishing.

## 8. First run on the owner's PC (2026-12-23)

- PC: RTX 4080 Laptop 12 GB, 32 CPU cores, CUDA PyTorch 2.16 (cu132). StarCraft II at `E:\StarCraft II` (set
  `SC2PATH`); `pc_check` now also looks there. Free disk: C: 17 GB, E: 113 GB, so keep big files on E:.
- `sc2_smoke`: **Victory** vs Easy on Acropolis in the real game (520 game-s), bot `fac31bd1` unchanged. On this game
  build burnysc2's ability IDs were out of date (KeyError 4135); fixed with `python -m sc2.generate_ids` in
  `.dev-data\sims\venv-sc2` (library tables only, the bot untouched). Results on this Windows build are not directly
  comparable with the sandbox's Linux 4.10 package.
- `setup_pc.ps1` fixed from the worker's report: burnysc2 in its own venv (numpy>=2), CUDA torch installed after
  `-e .[dev]` from the cu132 index, ffmpeg left to the owner (`winget install --id Gyan.FFmpeg -e`).

## 9. From a game on the PC to a tutorial video (owner, 2026-12-23)

Games played or trained on the PC feed the same tutorial funnel as the games made in the cloud sandbox:

1. **Worker records** a clean capture of the real game (no overlay, ≥ 1280x720, ≥ 30 fps) plus its provenance json
   (for StarCraft II: `sc2_live.py` writes both, with the frozen bot's hash and the game version).
2. **Worker uploads** it with the `upload_capture` job (`pc_capture.py upload`): private handoff dataset only.
3. **Command center checks** it (`pc_capture.py check <game>/<name>`): every sha256, ≥ 30 fps and 1280x720, the bot
   is the frozen one; the verdict goes next to it as `checked.json`.
4. **build_ready.py** lists only checked captures (`pc_captures` + the game's row) for the AI Video Studio session,
   which makes the tutorial; the owner approves it before anything is public. The rights category still decides:
   StarCraft II (`official_ai_license`) stays under `needs_review` until the owner reviews each item.

## 10. Premium footage (owner, 2026-12-23: "premium, viral, interesting scenes")

- **Camera follows the action** (`sc2_live.py --camera follow`, the default): every 3 game-seconds the observer camera
  moves to a fight (our army within 15 of enemies), else to our army when it is out on the map, else home. Only the
  camera moves; the frozen bot's decisions are untouched. The first two recordings (14:38) used a fixed base camera:
  they are kept as checked evidence, but the video uses the camera-follow ones.
- **Highlight log**: every camera switch (`kind: camera`, why fight/army/base, time) goes into `.events.jsonl` with
  first contact, losses, structures down and the result, so the AI Video Studio cuts straight to the battles.
- **1920x1080** when the PC can (`--size 1920x1080`), 30 fps; **VeryHard** opponents give closer, more dramatic games
  (Skyfleet won 19/24 there in round 2; the video states the real win rate, never only the wins).

## 11. GPU PC work (owner, 2026-12-23): 0 A.D. and Veloren filming, Rocket League, Dota 2, Beyond All Reason ready to go

The owner: "take profit of the GPU on the PC; continue with 0 A.D. and Veloren; prepare the artifacts for Rocket League,
Dota 2 and Beyond All Reason so that when I install and log in, no time is lost". Job kinds: `zad_replay_capture`,
`veloren_watch_capture`, `prepare_game`. Same rules as always: no synthetic input into any game, no online play, nothing
public without the owner, report failures as failures.

### 11.1 0 A.D.: film the logged fight through a replay (`zad_replay_capture`)

The RL interface never renders and saves no replay (job zad_capture failed for that reason). 0 A.D. can replay a
`commands.txt` with full graphics (`pyrogenesis -replay-visual=<folder>/commands.txt`). So:

1. Write `devtools/windows_pc/zad_replay.py`: import the frozen `zad_fight.py` (hash check, as zad_windows.py does), wrap
   `game.reset` / `game.step` / `game.evaluate` to record (a) the exact reset config (map, seed, players), (b) every
   step's actions + player ids, one RL step = one 200 ms turn, (c) each `spawn` (template, owner, x, z) in order.
2. Write the replay: `start <attributes json>` (the reset config), then per step `turn <n> 200` + `cmd <player> <action
   json>` lines, then `end`; plus `metadata.json` if A26 needs it (check a replay A26 writes in a normal game for the exact
   format: Documents/My Games/0ad/replays/0.0.26/...).
3. The spawns are not commands: add them with a trigger script in the always-loaded **user mod**
   (Documents/My Games/0ad/mods/user/maps/scripts/botmmo_spawns.js) and list it in the start attributes'
   `settings.TriggerScripts`; spawn in the same order at the same point (before turn 0) so entity ids match. The same
   trigger script `warn()`s the soldier count per side every 50 turns, so a headless `-replay` run shows the end state.
4. Check: `pyrogenesis -replay=...` (headless) must end like the log (seed 103: win, +3 soldiers). Only then film:
   `-replay-visual`, window 1280x720, record with sc2_live.WindowRecorder / zad_windows' DesktopRecorder, 30 fps, plus a
   provenance json (fight hash 71ba5090…, seed, log line, replay sha256). Upload with `upload_capture --game 0ad`.
5. If ids do not match or the end differs, report exactly where; do not film a different fight.

### 11.2 Veloren: the owner plays, our model labels (`veloren_watch_capture`)

Our Veloren model is a **watch** model (it tells the time of day from the picture); it does not play. So no input is
needed from us: the owner moves the character by hand.

1. `veloren-server-cli` from the installed weekly build, a NEW world seed (params.seed, never used in training or the
   test), the server sets the time of day (admin command `/time dawn|noon|dusk|night` from the server console, ~15 s each).
2. The owner starts Voxygen, joins `127.0.0.1`, hides the chat and walks or flies around.
3. A script (`devtools/windows_pc/veloren_watch.py`) records the window (WindowRecorder, 1280x720 30 fps) and runs the
   model on each frame (CUDA), writing per-frame events (`t`, `label`, `confidence`, `truth` = the time the server set) and
   a presentation-capture.v1 json. Report accuracy against the server's time. Upload with `upload_capture --game veloren`.

### 11.3 Rocket League, Dota 2, Beyond All Reason: ready before install and login (`prepare_game`)

Get everything ready that does not need the game installed or an account; install nothing, log in nowhere:

- **rocket_league:** RLBot v5 (official, free; the owner installs Rocket League from Epic and logs in). Prepare a venv
  with RLBot, `devtools/rlbot/botmmo_striker.*`, a match config (1v1 vs Psyonix bots, offline LAN match), the recorder,
  and a dry run of the bot code without the game. Report: RLBot version, what the owner must click.
- **dota2:** Valve's bot scripting (Lua). Prepare the copy step for `devtools/dota2/bots/` into
  `dota 2 beta/game/dota/scripts/vscripts/bots/`, a local lobby recipe (bots vs bots, no matchmaking), the recorder.
  Report: the owner's steps (Steam install, Dota 2, start a local lobby).
- **beyond_all_reason:** free open-source RTS (Recoil engine). Prepare: where the official installer puts the game,
  a skirmish script (`script.txt`) for AI vs AI (our AI later: Lua widget or native AI interface), headless spring
  binary use if available, the recorder. Report the owner's steps (official installer from beyondallreason.info).

Each one ends with a short `docs/pc-game-runbooks.md` update and a pushed result branch.
