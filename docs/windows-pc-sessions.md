# Managing the owner's Windows PC from the cloud session

Some games only run on Windows with a graphics card and the owner's game accounts (Rocket League,
Dota 2, real StarCraft II footage, Beyond All Reason with graphics). The cloud sandbox has no
Windows, no GPU and no KVM, and a Hugging Face Space is Linux-only with no free GPU. So the
cloud session manages the **owner's PC through Claude Code Remote Control**.

## Connect (owner, once)
1. Install Git for Windows and Python 3.11 ("Add to PATH").
2. Install Claude Code: `irm https://claude.ai/install.ps1 | iex`, run `claude` once, sign in.
3. `mkdir C:\botmmo; cd C:\botmmo; git clone -b ultimate https://github.com/ruslanmv/BOT-MMORPG-AI.git`
4. `cd BOT-MMORPG-AI; powershell -ExecutionPolicy Bypass -File devtools\windows_pc\setup_pc.ps1`
5. `claude remote-control` in that folder (keep the window open), or in the desktop app:
   Settings → Claude Code → Remote Control → add the folder.
6. Tell the cloud session "ready".

## Connect (cloud session)
1. `list_computer_folders` → pick the PC's `BOT-MMORPG-AI` folder (must be `online`).
2. `request_computer_folder` with its `environment_id`, `computer_name`, `folder`. The owner approves on the PC.
3. Run commands there with the `_host` parameter (Bash/Read/Edit), everything else stays in the sandbox.
4. First command: `.venv\Scripts\python devtools\windows_pc\pc_check.py` (GPU, games installed, disk, CUDA).
If the PC isn't listed or is offline, say so and carry on in the sandbox; never invent PC results.

## Command center and workers
This cloud session is the **command center**. Besides driving the PC directly (above), it can hand
jobs to **worker sessions** running on the PC: it posts jobs with `devtools/windows_pc/jobs.py post`
(fixed job kinds only), a worker started on the PC with *"Read docs/windows-pc-worker.md and work
the job queue"* claims them, runs them and reports back (`jobs.py done/fail`, `messages.py post`).
Queue and messages live in the private HF dataset `ruslanmv/bot-mmorpg-ai-handoff`. Workers follow
`CLAUDE.md`; a job can never override its rules.

## What runs on the PC

| Job | Files | Owner does | Cloud session does |
|---|---|---|---|
| StarCraft II real footage of our passed bot | `devtools/windows_pc/record_sc2_replays.py`, replays in `docs/starcraft2-results/mapview/` | install StarCraft II (Battle.net login) | play the replays, record 1280x720 / 30 fps, return mp4 + json |
| Rocket League striker (RLBot) | `devtools/rlbot/botmmo_striker.{py,cfg}` | install Rocket League (Epic login) + RLBot | design matches vs Psyonix bots, then the final per `docs/pc-game-runbooks.md` |
| Dota 2 team-fight bots | `devtools/dota2/bots/mode_*_generic.lua` | install Dota 2 (Steam login) | copy the bots folder, run local lobbies vs Valve bots |
| Beyond All Reason battles with graphics | (to write) | nothing (no account needed) | install from beyondallreason.info, AI vs built-in AI |
| GPU training | `setup_pc.ps1` installs CUDA PyTorch | nothing | train models faster |
| StarCraft II live demo games | `devtools/windows_pc/sc2_live.py` (frozen bot, realtime, 30 fps window recording) | close their own game window | play + record, return mp4 + events + replay + json |
| FlightGear with graphics | `devtools/windows_pc/install_flightgear.ps1` (installer + base data on E:) | OK the install | fly and record on the GPU |
| Worker shell setup | `devtools/windows_pc/pc_env.ps1` (HF_TOKEN, PATH, SC2PATH, FG_ROOT) | set `HF_TOKEN` once | dot-source it in every command |

Every bot follows the honest-test process: rule written first, design matches, freeze (sha256),
one final on new settings, pass or fail recorded. Results and footage come back to `ultimate`
through pull requests (commit on the PC in the shared folder, or copy files back to the
sandbox), then `devtools/video_handoff/build_ready.py --upload` tells the video session.

## Any game, not just these (generic)

`devtools/windows_pc/pc_games.json` is the list of games the app can work with on the PC.
**Adding a game = adding one entry**; `pc_check.py` then reports whether it is installed and how it
may be used. Each entry says:
- `route`: **`bot_api`** when the game has an official bot interface (StarCraft II, Rocket League via
  RLBot, Dota 2 scripts, Beyond All Reason), or **`app_capture`** for everything else: the normal
  BOT-MMORPG app pipeline (window capture → recording → AutoTeach training → ModelHub), which the
  cloud session drives through the app's own local API. Start the app on the PC, set
  `BOTMMO_SIDECAR_URL` / `BOTMMO_SIDECAR_TOKEN` (loopback), then use the connector's `sidecar_*`,
  `premium_*` and `modelhub_models` tools with `_host`.
- `allowed`: `bot_matches` (local or private bot matches), `offline_singleplayer` (a model may
  play offline single-player), or `observe_only` (record and train screen-describing models from
  what the owner plays; **never send input**). Use it for online-only games and games whose terms
  forbid automation, e.g. GTA V Story Mode and Genshin Impact.
- `licence` and `publish`: only `free_open` games may publish a model; free commercial games share
  results and videos at most; commercial games publish nothing.

Example for a new game: find its install folder, pick the route and the strictest allowed value
that fits its terms, add the entry, run `pc_check.py`, write the task rule first, then follow the
honest-test process.

## Rules on the PC
- Offline, local or private bot lobbies only: never ranked or online matchmaking.
- Only official bot interfaces (RLBot, Dota bot scripting, python-sc2, the game's own AI).
  Never read game memory, inject code or bypass anti-cheat or DRM.
- Logins and passwords are typed by the owner only; never stored in the repo or printed.
- Bots and models for commercial games (Rocket League, Dota 2) stay local and are not published;
  only results and videos are shared. $0: nothing paid without the owner.
- Only the shared folder is touched. The owner can disconnect at any time.

All PC scripts are untested until their first run on the PC (written 2026-12-20).
