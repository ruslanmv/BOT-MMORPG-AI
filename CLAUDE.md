# BOT-MMORPG-AI — guide for Claude Code

Desktop app (Tauri 1.x shell + Python FastAPI sidecar) that records gameplay,
trains PyTorch models and runs them. The Premium AutoTeach plugin adds a guided
teacher→student training workflow on top of the existing trainer and ModelHub.

## Use the project connector

`.mcp.json` registers **bot-mmorpg-dev** (`devtools/claude_connector/server.py`,
stdlib-only, starts even when dependencies are broken). Prefer its tools over
ad-hoc shell commands:

| Need | Tool |
|---|---|
| Orientation, branch, dirty files | `project_map` |
| Why won't it start / import | `environment_check` |
| Verify a change | `run_tests` (file, dir or node id), `lint` (changed files) |
| AutoTeach Lite | `autoteach_benchmark`, `autoteach_coverage` and [the optional review plugin](docs/ai-assistants.md) |
| Backend bug | `sidecar_start` → `sidecar_status` → `sidecar_request` → `recent_errors` / `sidecar_logs` → `sidecar_stop` |
| AutoTeach job failed/blocked/rejected | `premium_jobs`, `premium_job`, `premium_lineage`, `premium_policy`, `premium_plan`, `premium_demo` |
| Models on disk | `modelhub_models` |
| OllaBridge teacher check | `ollabridge_models`, `ollabridge_preflight`, `ollabridge_chat` |
| Voice (SonicAgent) | `voice_status`, `voice_list`, `speak` (optionally plays it), `transcribe`, `voice_roundtrip` |
| Free test worlds (dev only, never shipped) | `sim_catalog`, `sim_setup`, `sim_frames` (MetaDrive, Flare, highway-env, CarRacing, Crafter, ViZDoom, LunarLander, NetHack, Miniworld, Knights Archers Zombies: frames + ground truth, `devtools/sim_games/`) |
| Install a free test game (dev agent only, never the app) | `BOTMMO_DEV=1 python devtools/play/install_game.py list` / `install <game> [--with-player]`: approved list, pinned versions, own folder `.dev-data/games/<game>/venv`, audit log `.dev-data/games/install-audit.jsonl`. The app has no install button or route. |
| Bot arena (online games where bots are allowed, own servers) | `bot_tasks` → `bot_task` (rule doc, results) → change the bot → `bot_arena_run` (design seeds/maps only, local) → `bot_arena_job`; registry `devtools/bot_arena/tasks.json` |
| See and drive game windows on the Windows PC (remote training; any game; any vision model via OllaBridge) | `pc_windows` → `pc_screenshot` (game pixels only, returned as an image) → `pc_click` (left/right/double) / `pc_key` / `pc_hold` (keys together, e.g. w+shift) / `pc_mouse` (look, scroll, drag) → `pc_move_window`. Owner switches on the PC: `BOTMMO_PC_CONTROL=1`, `BOTMMO_PC_GAMES=game.exe` (or `*`); private apps never; only the game in front; logged. Teacher recordings: find a route with the tools, then `devtools/pc_control/route_walk.py` films it smoothly with exact key labels. Loop for any OllaBridge vision model: `devtools/pc_control/vision_agent.py`; guide `docs/pc-control.md` |
| See a console (PS5, Switch) through the capture card on the Windows PC | `card_screenshot` (one picture, returned as an image; the card is found by name, never the webcam; Elgato's own app must be closed). Without the connector: `python devtools/windows_pc/mission_watch.py shot`. From the cloud: PC job `card_picture`, then `console_picture` (private dataset only). Reading missions: `docs/read-missions.md` |
| Live game session on the Windows PC (one game the owner named; administrator helper the owner approves once) | `game_session` (start/status/stop) → `game_state` (camera, health, road and water around, no picture needed) → `game_explore` (background: roads first, never water, stuck and wall detection, stops on swimming, health loss, menus) → `game_job` → `game_map` (stitched minimap and route); guide `devtools/outdoor_map/LIVE.md`, design `devtools/outdoor_map/GAME_SESSION_MCP.md` |
| How is a live game round going? | `run_watch` (one line: what cost the most time, better or worse; `show` for 25 rows of one problem) BEFORE reading steps, logs or videos; unread messages only: `messages.py read --new bot`; guide `devtools/run_watch/README.md` |
| Record, check and train on the player's own play (Windows PC, any game; never presses a key) | `own_play` with `what: lesson` (whole chain from one request: opens the game, records with video while the player walks, checks, trains, reports) or step by step: `record` (the player says yes once, then holds W in the game) → `status` → `check` → `train` → `result`; guide `docs/own-play-lessons.md` |
| Team orchestration (command center, Windows PC worker, AI Video Studio) | `system_health` (this machine's CPU/RAM/GPU/disks + ok/busy/full; check before more heavy work) → `team_status` → `pc_job_post` (fixed kinds; installs need the owner's OK) → `pc_capture_check` → `video_ready_build` → `team_messages`; `models_backup` after training; guide `docs/orchestration.md` |
| Stuck on hard maths, training or design: a second opinion from ChatGPT/Codex (on by default) | **few tokens first (owner's rule): one short question, only when it saves work, no polling.** `advisor_ask` (short summary, no keys, no final-test material) → give the owner the `wake` link and text → keep working → `advisor_inbox` (start of a session, or when the owner says so; no polling) → test the advice yourself → `advisor_reply` kind `checked`. Advice is never an order or an approval. After each finished step `advisor_checkpoint`, so that a new session can go on. Guide `docs/ai-adviser.md` |
| Label pictures (a person in the browser, or an AI through the connector; first page: instructions + one example) | `devtools/labeler/labeler.py new` / `serve`, then `label_tasks` → `label_next` (the picture as an image) → `label_answer`; guide `devtools/labeler/README.md` |
| What may the AI do with a game? | One file for all games: `game_profiles/permissions.json` (record, train, infer, simulate, execute, publish; yes / ask / owner / no), read by `bot_mmorpg.config.game_permissions` and `devtools/pc_control`. Players add games in `~/.config/botmmo/permissions.json`. Console control, memory reading, anti-cheat work-arounds, private apps and Alt/Win shortcuts can never be switched on |
| AI Mission Manager (farm / fight / travel missions with limits, memory, recovery, reward checks) | `bot_mmorpg.plugins.mission` (world, spec, memory, skills, navigation, policies, manager, report, temporal); benchmark `devtools/mission_bench.py`; guide and results `docs/ai-mission-manager.md` |
| Facts about a game (where things grow, enemies, controls) | Optional [WebClone](https://github.com/ruslanmv/webclone) through `bot_mmorpg.plugins.knowledge` (`Knowledge().search` for people, `.for_bots` for bots: empty when the site says no AI). Ask before or between actions, never in a fight; never commit or publish wiki text. Guide `docs/game-knowledge.md` |
| Model factory (dev only) | **Improve models:** `factory_advise` (what to do next, ranked) → `factory_start` (`make`, `optimize` or `measure`) → `factory_job`; `factory_scores` shows each game's fresh-score history. **Smart Base (optional genre starting points, Apache-2.0):** `smartbase_list`, `smartbase_build` (new version, never overwrites) → `smartbase_job`; design `docs/genre-base-models.md`. **One step:** `factory_status` → `factory_start` (`make` a model or `optimize` the current one; runs in the background) → `factory_job` (gate + fresh-test verdict, `ready_to_publish`, card score). Step by step: `sim_train` → `sim_eval` → `store_search`. Admin only, owner-approved, free games only: `model_publish`, `model_approve` (need `confirm: true`) |

Slash commands: `/debug-sidecar`, `/debug-autoteach-job`, `/check`.

Codex, Gemini and Cursor can use the same local connector. ChatGPT has a separate read-only review server. See [assistant setup](docs/ai-assistants.md) and [shared rules](AGENTS.md).

The connector uses `.venv` (or `BOTMMO_PYTHON`) for anything needing torch. To
inspect an app that is already running, set `BOTMMO_SIDECAR_URL` (loopback) and
`BOTMMO_SIDECAR_TOKEN` before starting Claude Code. OllaBridge Cloud credentials
come from `BOTMMO_OLLABRIDGE_CLOUD_KEY` or a device paired into
`~/.config/botmmo/pair.json` — never commit or print them. The Premium tab's
optional **Sign in with OllaBridge** (`plugins/ai_training/account.py`,
`/premium/ollabridge/*`) writes that file (two ways: approve the app's code on the website, or paste the
website's "Pair a device" code, `POST /device/pair-simple`); it only adds Cloud features, and nothing offline depends
on it. The simple AI chat (launcher + desktop app) starts on OllaBridge (owner, 2027-01-01: one simple
setup in `tauri-ui/js/aiprovider.js`, Online or On this PC, every field with a default value): OllaBridge Local (loopback only, no key), OllaBridge
Cloud (the same pair file), Gemini and OpenAI, and **never hard-codes model versions** (Gemini `gemini-flash-latest`,
OpenAI newest from `/v1/models`, OllaBridge first listed; `*_MODEL` overrides). Requests to OllaBridge Cloud need a
User-Agent (Cloudflare answers 403 without one). Voice tools call
SonicAgent at `BOTMMO_SONIC_URL` (default the `ruslanmv/SonicAgent` Hugging Face
Space; https, or http on loopback for a local container) with
`BOTMMO_SONIC_API_KEY` (the service's `SONIC_API_KEY`). WAVs go to `.dev-data/claude/voice/`.

## Layout

- `src-tauri/src/main.rs` — Rust commands; `premium_api` forwards only allowlisted `/premium/*` routes.
- `tauri-ui/` — launcher UI (`main.js`, `js/premium.js`, `wizard.js`).
- `modelhub/tauri.py` — the sidecar (`/health`, `/diagnostics`, `/modelhub/*`, `/jobs`, `/premium/*`).
- `src/bot_mmorpg/scripts/train_model.py`, `models_pytorch.py` — legacy trainer and model registry.
- `src/bot_mmorpg/plugins/platform_bridge/` — capabilities, platform/connector/game catalog, session policy, frame sources, research simulator.
- `src/bot_mmorpg/plugins/ai_training/` — plan schema + hash, runner (jobs, lineage, rollback), dataset, evaluation gate, export, OllaBridge gateway client, API, CLI.
- Docs: `docs/ai-training-studio*.md`, `docs/premium-autoteach-*.md`, `scripts/debug_recipe.txt`.

## Commands

- Tests: `.venv/bin/python -m pytest tests -q` (~2 min; torch on CPU is fine).
- Lint like CI: `uv run ruff check src/ tests/` and `uv run ruff format --check src/ tests/` with the
  ruff pinned in `uv.lock` (0.15.0), which CI uses and which passes on the whole repo. A newer ruff
  reports hundreds of findings in existing code and suggests `X | None`: don't apply that. The
  package supports Python 3.9 (CI tests it), and FastAPI/pydantic evaluate annotations at runtime,
  so keep `Optional[...]` in signatures they read.
- Offline AutoTeach demo: `python -m bot_mmorpg.plugins.ai_training.cli demo --mode visual --data-root .dev-data/demo`.
- Sidecar only: `make dev-sidecar`; smoke test: `make dev-sidecar-test`; full app: `make dev` (needs WebKitGTK on Linux).

## Model factory rules

For the private neural player workflow, see [Game Model Factory](docs/foobillard-factory.md).
Run `./factory --help` for the eight stages. Both FooBillard++ finals are already scored.
The [Dust Racing 2D factory](docs/dust-racing-factory.md) uses `dust_racing`. Its five final circuits are spent. Use archived scores and practice laps only.
The [Blobby Volley 2 factory](docs/blobby-volley-factory.md) includes `blobby_volley` and [the attack student](docs/blobby-volley-v2-results.md) `blobby_volley_v2`. Both failed. Keep the tests closed and these students out of Play. Run `./factory eligibility "X-Moto"` with each new title before building an adapter.
Make a [private review clip](docs/foobillard-factory.md#private-review-video) for each new playable model.
Show the owner the exact videos before any public release.
Use the [ten-game production order](docs/factory-first-ten.md) for this series.
After each factory milestone, [commit, push and verify the working branch](docs/foobillard-factory.md#save-progress).

Official models are made here for free, open-source test games only (never GTA or
other commercial games). Publish one only after it passes AutoTeach's gate AND a
fresh recording with a new seed (`sim_eval`); write the honest fresh-data score on
its card. **Every trained model is backed up** (owner, 2026-12-23): `devtools/backup_models.py backup` copies each new weights file (by sha256) to the PRIVATE dataset `ruslanmv/bot-mmorpg-ai-backups` with an index of where it came from; run it after every training job (PC job `backup_models`), `restore <sha16> <dir>` brings one back. Private: publishing still only via `model_publish`/`admin.py approve`. Every published model also has an **evidence video** (30-60 s of the model on
that fresh recording): the factory makes it when a model passes (`evidence_video` in
`factory_job`), `model_publish` requires it (uploaded as `evidence.mp4`), and it goes to
`ruslanmv/bot-mmorpg-ai-videos` (`devtools/sim_games/batch/upload_model_videos.py`). Repo names start with `autoteach-`, licence matches the game's, games are
linked to their official sites and never bundled. The approved list
(`ruslanmv/bot-mmorpg-ai-approved`) is changed only through `model_approve`, which
re-checks the file and pins its weights hash. See `docs/model-store.md`.

Two audiences on the approved list: **dev** (default) for the retro test worlds in
`devtools/sim_games/` that tune the algorithms and unit tests: players can still see
them under 🧪 Test worlds, but never among the recommended models; **public** only
for models of good, modern free games, and only on the owner's word. Models for
commercial games (GTA, Genshin Impact, …) are never published: players train those
themselves on their own PC with the same pipeline.

**New games (owner, 2027-01-01):** "In our app only we share premium games only" / "On internet all" / "Keep as it is
now but for future versions". The games in the app today stay. From now on only good-looking (premium) games are
added to the app. Simple-looking ones (Crafter, MiniGrid, …) go online only: Hugging Face, videos, website. Do not
approve those, and leave the tag `bot-mmorpg-ai` off their model card, because the app lists every model with that tag.

**Our aim (owner, 2026-12-26):** "Create your own gaming AI. Teach it. Train it. Challenge it. Share it." A platform a
15-year-old can use without code, honest enough for researchers: [docs/vision.md](docs/vision.md). Public results page
(wins and fails, built from evidence): `devtools/benchmarks/build.py` -> `docs/benchmarks/results.json` ->
`docs/benchmarks.html`; rebuild it after every final test.

**No models or logs in this repository (owner, 2026-12-29):** they go to Hugging Face. Here only the essentials: short results in the task doc and small final scores that the website reads. See `docs/archive.md`; `tests/test_repo_stays_small.py` checks it.

**Start here in a new session:** `docs/PROGRESS.md` (who does what, goals, state now), then `docs/physics/README.md` (shared research history: physics and maths for an autonomous player; add every result there, failures too), then `docs/lessons-learned.md` (what worked, what failed, the honest-test process; add to it whenever you learn something), then `docs/world-model-kit.md` (an AI that thinks ahead: steps, reusable parts, when to stop), then `docs/claude-session-handoff.md` (rebuild the sandbox,
gotchas, what works and what failed). To add a free game: `docs/adding-a-free-game.md`. First-person games: `docs/first-person-ai-kit.md` (reusable eyes, mouse, test runner; `devtools/first_person_kit/new_game.py`). Saved scripts: `devtools/ui_checks/` (Playwright
UI checks and screenshots), `devtools/sim_games/batch/` (recording batches, AI-label
measurements), `devtools/sim_games/{demo_video,gallery,fg_pilot}.py`.

Public games: the plan and the researched list of free games our AI may play
(SuperTuxKart 1.5 first, verified running here via `pystk2`) are in
`docs/free-games-ai-play-plan.md`. Real-time play runs on our small models; OllaBridge
is the single gateway for slower "smart brain" calls (plans, advice, turn-based moves).

## Who reads the README

Players are young people, mostly teenagers (about 15). Every README and
player-facing text: plain words, no jargon, pictures first, short sentences.
Keep the original README text as it is on `master`. New things go in the short
"⭐ New: Premium AutoTeach" section, which sits just before "Troubleshooting"
(owner, 2026-12-21), not at the end.

## Rules that must not regress

- **Home page (owner, 2027-01-02): only the best, good-looking games.** `docs/index.html` starts with our best-looking game
  (StarCraft II) and shows only good-looking, top games. Simple-looking games (Crafter, CarRacing, Miniworld, ...) are
  forbidden there; they stay in the Game Library. `tests/test_factory_homepage.py` checks it.
- HDMI/capture cards give video and audio only. Never treat them as controller telemetry or a console control API.
- Privileged capabilities require **verified** evidence; unknown means no. Console control is never granted.
- **Project focus (owner, 2026-12-19): online multiplayer automation, where bots are allowed.**
  Allowed: online games and platforms whose rules permit bots or are built for them (Screeps,
  Battlesnake, MIT Battlecode, Robocode Tank Royale, Lux AI, CodinGame bot arenas, Neural MMO, …),
  and our own or private servers (OpenTTD, Warzone 2100, Wesnoth, Luanti, 0 A.D., …) where players
  know they face bots. Use only official interfaces/APIs. Every public online entry or deployment
  needs the owner's OK first.
  **Choosing the next game (owner, 2026-12-20):** prefer top-rated games with the best-looking
  UI that run well in this sandbox (CPU only, 4 cores) and, where possible, can be played
  online by bots (built for bots or bots allowed). Retro or numbers-only games only as quick
  test worlds.
  **Publishing without asking (owner, 2026-12-20):** once a game's bot or model is ready and
  passed its final test, publish it or enter it online without asking again, as long as it is
  documented (task doc / model card with the honest score), has its video and its tutorial,
  and **costs nothing** ($0: free tiers only; anything paid, e.g. buying Screeps World, still
  needs the owner). Online entries already approved: Screeps official world, Battlesnake.
  **Public or test world (owner, 2026-12-20):** good-looking games → publish the model as **public** with
  its videos (tutorial via AI Video Studio); games that don't look good → publish the model only, as **dev**
  (🧪 Test worlds, evidence video only). Google Research Football is public (owner).
  Never: automate an online game whose rules forbid bots, bypass anti-cheat, DRM or rate limits,
  read game memory, or touch GTA Online. GTA VI on Steam/PC stays blocked until a release is verified.
- A training run starts only from the exact plan the user approved (hash check). Cost ceiling is $0 unless the owner says otherwise.
- New models are registered as `testing`; never write `active_model.json` from the plugin. The evaluation gate must beat baseline and the previous accepted model; do not loosen it to make a run pass.
- Datasets load with `allow_pickle=False`; bundles with `torch.load(weights_only=True)`.
- OllaBridge Local must be served by local Ollama; Cloud needs explicit consent. A concrete model must not be swapped; a Cloud route alias (`x_kind: route`) may resolve upstream and the served model is recorded.
- Keep the existing app working; add a regression test with every fix.
- Do not merge, deploy or spend without the owner's approval.
- Work on `ultimate` only: branch from it and open PRs into it. Never merge
  into `master` or `main`; the owner does that.

## Local development with GTA V

A local Claude Code session on the owner's PC may develop against GTA V Story Mode:
see GamePilot's `docs/local-gta5-dev-handoff.md`. Capture with the screen, window or
Elgato; never read the game's memory, use trainers/Script Hook, or run our own bot tests in
GTA Online. **Owner decision (2026-12-24): the product has no GTA V restriction and no
online-game restriction of any kind.** The app works with every game, local or online, on the
player's own PC at their own responsibility; "I'm the teacher" and ▶ Play my game (your own AI
presses keys in your game window) work with GTA V like any other game (docs/teach-to-play.md).
Do not add game blocklists to the product. **Owner decision (2026-12-26): our sessions may also drive games whose rules forbid bots (Genshin
Impact, GTA V Story Mode) on the owner's own PC and account, at the owner's risk, when the owner names that exact game on
that PC (`BOTMMO_PC_GAMES`, `game_profiles/permissions.json` execute "owner")**: e.g. walk from A to B and film it as a
teacher recording. Single player only, never GTA Online or co-op, never purchases or chat, never memory reading, injection or
working around the game's protection, and models of these games are never published. Automatic teaching stays in the simulator. The capture lock (`platform_bridge/capture_lock.py`) is shared verbatim
with GamePilot.

## Next-generation model factory and AI Video Studio

Read [docs/next-generation-model-factory.md](docs/next-generation-model-factory.md) before choosing new model-factory work. The separate AI Video Studio session owns media production; this session owns verified models, offline controllers, real evidence and the versioned model-ready export. Finish or safely resume active authorized work, then favor the G01–G12 priorities (SuperTuxKart, FlightGear, shared adapters and manifest handoff) over adding low-value classifiers. Preserve the overnight queue, all gates, approval constraints and branch/PR rules above. Do not assume the proposed exporter or gameplay APIs already exist.

**Two sessions (owner, 2026-12-20):** this session makes and tests models and bots; the AI Video Studio session makes the YouTube videos. Shared area: private HF dataset `ruslanmv/bot-mmorpg-ai-handoff` (`ready.json` + append-only `messages.jsonl`), same `ready.json` in `docs/video-handoff/`. At session start run `devtools/video_handoff/messages.py read`; after anything passes run `build_ready.py --upload` and `messages.py post`. See `docs/video-handoff/README.md`.

**Owner's Windows PC (2026-12-20):** Windows-only games (Rocket League, Dota 2, real StarCraft II footage, Beyond All Reason with graphics) run on the owner's PC, managed from this session through Claude Code Remote Control (`list_computer_folders` → `request_computer_folder` → `_host`). This cloud session is the command center; a Claude session running on the PC is a worker and starts with `docs/windows-pc-worker.md` (job queue `devtools/windows_pc/jobs.py`). Current PC work (owner, 2026-12-23): StarCraft II real-game play and footage, then GPU training and Windows-only games: `docs/windows-pc-starcraft-handoff.md`. Guide and scripts: `docs/windows-pc-sessions.md`, `devtools/windows_pc/`, `devtools/rlbot/`, `devtools/dota2/`.

**Tutorial videos:** enabling the tutorial is the last step of publishing every new public model, so our games spread on YouTube (checklist: section 0 of the handoff below): BOT supplies a clean capture + per-frame events and a catalog entry with `"tutorial": null`; the video is made with AI Video Studio and approved by the owner. Read [docs/video-tutorials-handoff.md](docs/video-tutorials-handoff.md). The SuperTuxKart tutorial is already done (do not redo it); next is FlightGear. Continue the plan in the owner's order: 0 A.D. → G03 steady flight → G07 Play mode → G06 review → G05 LunarLander → G08 Luanti → G09. **No more SuperTuxKart driving retries** (owner, 2026-12-19): its published kart-close model and tutorial already work. **Exception (owner, 2026-12-21):** the G02c Kart Pilot design (`docs/stk-runnable-design.md`) is a go, to make a Runnable SuperTuxKart and then its new tutorial.

**Game Scout / Mission Control (2026-12-20):** `devtools/next_games/` is the dashboard of all 100 games. When you start or finish real work on a game, run `python3 devtools/next_games/registry.py activity start|done <game_id> "..."`, then rebuild (`registry.py build`, `mission.py`, `public_roadmap.py`). Statuses come from evidence only; never type a status by hand. See `devtools/next_games/README.md`.

**Publishing guardrail (owner, 2026-12-20):** before publishing any video, model, screenshot, page or promotion, check the game's rights category in `devtools/next_games/rights.py`: 🟢 distribution_eligible (normal rules), 🔵 official_ai_license (e.g. StarCraft II: develop and train freely, publish only after the owner reviews each item), 🟡 research_only (local work fine; nothing public until the owner approves the exact material), 🔴 restricted (we publish nothing for it). It only limits what we publish: the app keeps working with every game, which players use on their own PC at their own responsibility; our sessions send bot input to games whose rules forbid bots only as the owner decided on 2026-12-26 (above: the owner names the exact game on their own PC; single player; never published). See `docs/publishing-guardrails.md`.

For a new ML player or handoff between Codex, ChatGPT and Claude Code,
start with [the shared student factory](docs/student-factory.md).
Run `python -m devtools.play.student_factory status` with `src` on PYTHONPATH.
Verify saved scores without repeating held-out worlds.

For new playable models, follow [Release the student](docs/neural-student-factory.md).
Use full game scripts for lessons and baselines only. Ship the tested neural
action model as data on Hugging Face. Keep executable teachers out of player
downloads. Preserve the existing release gates and historical packages.
