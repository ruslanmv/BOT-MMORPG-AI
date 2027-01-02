# BOT-MMORPG-AI — guide for any AI coding assistant

This file is for ChatGPT/Codex, Gemini, Claude and any other assistant that reads `AGENTS.md`.
**`CLAUDE.md` is the full rule set and applies to every assistant, not only Claude: read it first.**
Then `docs/claude-session-handoff.md` (how to rebuild the sandbox, what works, what failed).

Before improving a model or bot, read `docs/lessons-learned.md` (what worked, what
failed, the honest-test process) and add what you learn to it.

To make an AI that plays by thinking ahead (learned world model, planning, built-in physics), start with
[the world-model kit](docs/world-model-kit.md): commands, reusable parts, what failed and when to stop.

For the private neural player workflow, see [Game Model Factory](docs/foobillard-factory.md).
Run `./factory --help` for the eight stages. Both FooBillard++ finals are already scored.
The [Dust Racing 2D factory](docs/dust-racing-factory.md) uses `dust_racing`. Its five final circuits are spent. Use archived scores and practice laps only.
The [Blobby Volley 2 factory](docs/blobby-volley-factory.md) includes `blobby_volley` and [the attack student](docs/blobby-volley-v2-results.md) `blobby_volley_v2`. Both failed. Keep the tests closed and these students out of Play. Run `./factory eligibility "X-Moto"` with each new title before building an adapter.
Make a [private review clip](docs/foobillard-factory.md#private-review-video) for each new playable model.
Show the owner the exact videos before any public release.
Use the [ten-game production order](docs/factory-first-ten.md) for this series.
After each factory milestone, [commit, push and verify the working branch](docs/foobillard-factory.md#save-progress).

## The project connector (MCP)

`devtools/claude_connector/server.py` is a standard MCP server (stdio, Python standard library
only; it starts even when dependencies are broken). Despite the folder name it works with any MCP
client. How to connect ChatGPT/Codex, Gemini CLI or Claude Code: `docs/ai-assistants.md`.

| Need | Tools |
|---|---|
| Orientation, health | `project_map`, `environment_check`, `run_tests`, `lint` |
| AutoTeach Lite | `autoteach_benchmark`, `autoteach_coverage` and the [review plugin](docs/ai-assistants.md) |
| Backend bugs | `sidecar_start` → `sidecar_status` → `sidecar_request` → `recent_errors` → `sidecar_stop` |
| AutoTeach jobs | `premium_jobs`, `premium_job`, `premium_lineage`, `premium_plan`, `premium_demo` |
| Improve vision models (free test games) | `factory_advise` → `factory_start` → `factory_job`; `factory_scores` |
| Bot arena (online games where bots are allowed, own servers) | `bot_tasks` → `bot_task` → `bot_arena_run` → `bot_arena_job` |
| Questions between Claude Code and ChatGPT/Codex (private mailbox, on by default; few tokens first: short answers, read only the folder you were sent to) | `advisor_inbox` with `me: "codex"` → `advisor_reply` with `from: "codex"`; `advisor_ask`, `advisor_status`, `advisor_checkpoint` (where you stand, for the next session); guide [docs/ai-adviser.md](docs/ai-adviser.md) |
| Smart Bases | `smartbase_list`, `smartbase_build`, `smartbase_job` |

Without MCP, every tool has a plain command behind it (see `devtools/bot_arena/tasks.json`,
`devtools/sim_games/batch/README.md`, `devtools/ui_checks/README.md`).

## Rules that must not regress (short version; CLAUDE.md wins)

- Bots only where they are allowed: online platforms built for bots (Screeps, Battlesnake,
  Battlecode, Robocode, Lux AI, …) and our own/private servers. Never automate an online game whose
  rules forbid bots, bypass anti-cheat/DRM/rate limits, read game memory, or touch GTA Online.
- Every public online entry, deployment, upload, publication or merge to `master`/`main` needs the
  owner's OK. Work on a branch from `ultimate`; PRs go into `ultimate`. Cost ceiling: $0.
- Every test has its pass rule written **before** the run. Tune on design seeds/maps only, freeze
  the bot (hash in the doc), run the final test once, record failures honestly, never loosen a gate.
- Datasets load with `allow_pickle=False`, bundles with `torch.load(weights_only=True)`.
- Never commit or print keys (OllaBridge, Hugging Face, SonicAgent).
- Players are teenagers: README and player text in plain words, pictures first.
- Tests: `.venv/bin/python -m pytest tests -q`. Lint: ruff 0.15 from `uv.lock`
  (`uv run ruff check src/ tests/`, `uv run ruff format --check src/ tests/`). Keep `Optional[...]`
  (Python 3.9 is supported). Add a regression test with every fix.

**Game Scout / Mission Control (2026-12-20):** `devtools/next_games/` is the dashboard of all 100 games. When you start or finish real work on a game, run `python3 devtools/next_games/registry.py activity start|done <game_id> "..."`, then rebuild (`registry.py build`, `mission.py`, `public_roadmap.py`). Statuses come from evidence only; never type a status by hand. See `devtools/next_games/README.md`.

**Publishing guardrail (owner, 2026-12-20):** before publishing any video, model, screenshot, page or promotion, check the game's rights category in `devtools/next_games/rights.py`: 🟢 distribution_eligible (normal rules), 🔵 official_ai_license (e.g. StarCraft II: develop and train freely, publish only after the owner reviews each item), 🟡 research_only (local work fine; nothing public until the owner approves the exact material), 🔴 restricted (we publish nothing for it). It only limits what we publish: the app keeps working with every game, which players use on their own PC at their own responsibility; our sessions still never send bot input into online games that forbid bots. See `docs/publishing-guardrails.md`.

PC control (see and drive game windows on the Windows PC; any vision model, also through OllaBridge): `system_health`, `pc_windows`, `pc_screenshot` (returns the image), `pc_click`, `pc_key`, `pc_move_window`; OllaBridge loop `devtools/pc_control/vision_agent.py`. What each game allows (record, train, infer, simulate, execute, publish) is in one file, `game_profiles/permissions.json`; input only with the owner's `BOTMMO_PC_CONTROL=1` and named games (`BOTMMO_PC_GAMES`), games whose rules forbid bots only when the owner names them exactly, never competitive anti-cheat games. AI Mission Manager: `bot_mmorpg.plugins.mission`, `docs/ai-mission-manager.md`; guide `docs/pc-control.md`.

Team orchestration (command center, Windows PC worker, AI Video Studio): connector tools `team_status`, `pc_job_post`, `pc_capture_check`, `video_ready_build`, `team_messages`, `models_backup`; guide `docs/orchestration.md`.

For a new ML player or handoff between Codex, ChatGPT and Claude Code,
start with [the shared student factory](docs/student-factory.md).
Run `python -m devtools.play.student_factory status` with `src` on PYTHONPATH.
Verify saved scores without repeating held-out worlds.

For new playable models, follow [Release the student](docs/neural-student-factory.md).
Use full game scripts for lessons and baselines only. Ship the tested neural
action model as data on Hugging Face. Keep executable teachers out of player
downloads. Preserve the existing release gates and historical packages.
