# Using AI assistants on BOT-MMORPG-AI (Claude, ChatGPT/Codex, Gemini)

Any assistant can help improve this project. They all get the same two things:

1. **The rules:** `CLAUDE.md` (full) and `AGENTS.md` (short, for every assistant).
2. **The project connector:** `devtools/claude_connector/server.py`, a standard **MCP** server
   (stdio, Python standard library only). The folder is called `claude_connector` for history;
   nothing in it is Claude-specific.

| Assistant | Reads rules from | Connector config in this repo | Notes |
|---|---|---|---|
| Claude Code | `CLAUDE.md` | `.mcp.json` | Loaded automatically |
| OpenAI Codex (CLI / IDE) | `AGENTS.md` | `.codex/config.toml` | If your version ignores project config, copy the block into `~/.codex/config.toml` with the absolute path |
| Gemini CLI | `GEMINI.md` (imports `AGENTS.md`) | `.gemini/settings.json` | Run `gemini` from the repo root; `/mcp` lists the tools |
| ChatGPT (web/desktop app) | paste or attach `AGENTS.md` | — | The web app only talks to *remote* HTTPS MCP servers. Our connector is local on purpose (it runs tests, starts the backend and reads local data). Use Codex for local work, or run a stdio→HTTP bridge on **loopback only**; never expose it to the internet |
| Any other MCP client (Cursor, VS Code, …) | `AGENTS.md` | point it at `python devtools/claude_connector/server.py` | Working directory = repo root |

Optional environment variables (all clients): `BOTMMO_PYTHON` (interpreter with torch, default
`.venv`), `BOTMMO_SIDECAR_URL` + `BOTMMO_SIDECAR_TOKEN` (inspect a running app),
`BOTMMO_OLLABRIDGE_CLOUD_KEY`, `BOTMMO_SONIC_URL` + `BOTMMO_SONIC_API_KEY`,
`BATTLESNAKE_ENGINE` (path to the Battlesnake rules CLI), `BOTMMO_BATTLECODE_DIR` (Battlecode
2026 scaffold). Keys go in the environment, never in a file in the repo.

## What an assistant can improve, and how

| Goal | Start with | Then |
|---|---|---|
| A vision model for a free test game | `factory_advise` | `factory_start` (make / optimize / measure) → `factory_job` |
| A bot for an online game where bots are allowed, or our own server | `bot_tasks` → `bot_task` | change the bot file, `bot_arena_run` (design seeds/maps only) → `bot_arena_job` |
| A backend bug | `sidecar_start`, `sidecar_request`, `recent_errors` | fix + regression test, `run_tests`, `lint` |
| The launcher UI | `devtools/ui_checks/README.md` (Playwright checks and screenshots) | |

The same rules hold for every assistant: write the pass rule before a test, tune only on design
data, freeze before the one final test, report failures as failures, and ask the owner before
anything public (online entries, uploads, publishing, merges to `master`).
