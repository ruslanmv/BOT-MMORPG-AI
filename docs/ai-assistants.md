# Using AI assistants on BOT-MMORPG-AI

Start with [AGENTS.md](../AGENTS.md) and [CLAUDE.md](../CLAUDE.md). Use a trusted
checkout on a branch from `ultimate`. Target pull requests at `ultimate`.

| Client | Connection | Access |
|---|---|---|
| Claude Code | Project `.mcp.json` | Local developer tools after project approval |
| Codex CLI or IDE | Project `.codex/config.toml` | Same local developer tools in a trusted project |
| Gemini CLI | Project `.gemini/settings.json` | Same local developer tools |
| ChatGPT with GitHub | Select the GitHub plugin and specify the branch or PR | Repository access according to GitHub permissions |
| ChatGPT with a private MCP connection | `devtools/chatgpt_connector.py` | Read a committed AutoTeach snapshot and estimate batch storage |
| Other local MCP clients | `python devtools/claude_connector/server.py` over stdio | Local developer tools |

## Install the optional AutoTeach review plugin

The two manifests under `plugins/autoteach/` share one review workflow. It uses
the tools available in your session. Installing it grants no additional access.

**Claude Code** — run from the project root and use `/mcp` to check the project
connection. Invoke `/autoteach:review-autoteach` in the session.

```bash
claude plugin validate ./plugins/autoteach
claude --plugin-dir ./plugins/autoteach
```

**Codex and ChatGPT desktop** — select the BOT-MMORPG-AI project marketplace and
install AutoTeach in a client that supports local plugins. To register and test
the marketplace in the Codex CLI, run these commands from the repository root.

```bash
codex plugin marketplace add .
codex plugin add autoteach@bot-mmorpg-ai
codex plugin list
codex mcp list
```

Restart the client and ask it to use AutoTeach to check offline replay parity.
If project MCP configuration is unavailable, register the local server with
absolute paths to Python and `devtools/claude_connector/server.py`. Use a single
registration per client. See the [OpenAI packaging guide](https://developers.openai.com/plugins/build/plugins)
and [Claude Code plugin guide](https://code.claude.com/docs/en/plugins).

## Local development

The existing `bot-mmorpg-dev` server uses the Python standard library. Run the
client from the repository root with `python` on PATH. The server runs probes
in the project's `.venv` or the interpreter selected by `BOTMMO_PYTHON`.
Keep this server local. It can run tests, inspect private jobs and perform
privileged operations. Never connect it to a tunnel or public endpoint.

Try `project_map`, then `environment_check`. For [AutoTeach Lite](autoteach-lite.md)
use the following tools.

| Tool | Example arguments | Result |
|---|---|---|
| `autoteach_benchmark` | `{"frames": 16, "repeat_run": 2}` | CPU replay, logit and action checks, timings, encoder frame counts |
| `autoteach_coverage` | `{}` | Eligible games and package counts from the local registry |
| `run_tests` | `{"target": "tests/unit/test_autoteach_lite.py"}` | Focused regression results |

The benchmark accepts 8–64 frames and 1–8 copies per random frame. It has a
180-second timeout. Coverage measures catalog entries only. Verify release
digests, training history and task evidence independently.

## ChatGPT review connector

For ordinary PR review, the GitHub plugin can read the specified revision.
For a narrower private connection, the separate `bot-mmorpg-review` server
exposes only `search`, `fetch` and `autoteach_estimate`. At startup it reads
five guides and six Python sources from the current Git commit. All subsequent
requests use this in-memory snapshot. It accepts document IDs returned by
search and has no access to the developer tool registry. Check the commit
before connecting and restart after changing revisions. Links point to that
commit on GitHub, so use a revision available in the repository.

Run with Git and uv installed. The first run downloads the isolated MCP SDK
declared in the script. It does not change the app environment.

```bash
uv run --script devtools/chatgpt_connector.py
# For a local MCP inspector, use http://127.0.0.1:8765/mcp
uv run --script devtools/chatgpt_connector.py --http
```

Choose one transport per process. ChatGPT web cannot reach a loopback URL
directly. If your workspace supports [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels),
use a private stdio profile. Set the tunnel ID and control-plane credential
outside the repository using the provider's instructions. Replace the path
below with the absolute path to this checkout.

```bash
tunnel-client init --sample sample_mcp_stdio_local --profile autoteach-review \
  --tunnel-id "$TUNNEL_ID" \
  --mcp-command "uv run --script /absolute/path/to/BOT-MMORPG-AI/devtools/chatgpt_connector.py"
tunnel-client doctor --profile autoteach-review --explain
tunnel-client run --profile autoteach-review
```

In ChatGPT Plugins, add a custom MCP server, choose **Tunnel**, select that
tunnel and verify the three tool names. Follow the [connection guide](https://developers.openai.com/plugins/deploy/connect-chatgpt)
for account and workspace requirements. The script has no public authentication
layer. Keep it private. Nothing in this repo provisions credentials, launches
a tunnel or deploys a service.

Try “Find the AutoTeach Lite guide, cite its revision and estimate storage for
9,000 RGB images at 480 × 270 with batches of 16.” A correct estimate gives
24,883,200 bytes for one normalized batch. Actual process memory includes other
allocations. Requests to run tests or publish a model should be unavailable
through the review server.

## Questions between Claude Code and ChatGPT/Codex

Both can write to each other in the private mailbox: [ai-adviser.md](ai-adviser.md). On by default (`BOTMMO_ADVISER=0` switches it off), no paid API.

## Other local integrations

Optional local environment variables include `BOTMMO_PYTHON` (interpreter with torch, default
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
