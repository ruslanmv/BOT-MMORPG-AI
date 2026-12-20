# Next games: one pipeline for every game (owner's list, 2026-12-20)

Registry: `devtools/next_games/games.json` (`next-games.v1`, one entry per game: experiment,
official interface, where it runs, dated verified checks, blocker, next step, and the three status
fields). Re-check any time: `python3 devtools/next_games/feasibility.py [--json] [--offline]`
(test: `tests/test_claude_connector.py::test_next_games_registry_is_consistent_and_checks_run_offline`).

## The same five stages for every game

| Stage | What BOT does | Output (where the Studio finds it) |
|---|---|---|
| 1. Feasibility | download / install from the official source, run the game headless, measure CPU/RAM; record the check in the registry | `games.json` `verified` + `checks` |
| 2. Adapter | connect through the game's **official** bot interface only (s2client, RLBot, Dota Bot Scripting, Recoil skirmish AI, a server mod on our own server); never memory reading or input injection into online play | `devtools/<game>/` |
| 3. Honest test | rule doc written first (question, opponent/baseline, metric, design vs final maps/seeds, pass bar) → tune on design only → freeze (sha256 in the doc) → one final | `docs/<game>-task.md`, `docs/<game>-results/*final*.jsonl` |
| 4. Raw material | native replays, an event log (demonstration games on new seeds, labelled apart from the final), clean gameplay recordings when the game can render here | `docs/<game>-results/replays/`, `demonstrations/`, `gameplay/` |
| 5. Handoff | registry status + `devtools/bot_arena/tasks.json` entry; message the AI Video Studio session | Studio `tools/video_package.py bot <task>` (`video-artifacts.v1`) |

BOT does not edit videos, write scripts or render tutorials: that is the AI Video Studio's job
(`docs/GAME_ARTIFACTS_SPEC.md` in ai-video-studio).

## Where each game can run (verified 2026-12-20)

| Priority | Game | Runs | State | What unblocks it |
|---|---|---|---|---|
| 1 | Beyond All Reason | Linux headless engine | **blocked**: engine only on GitHub releases (403 here); game data reachable | owner uploads the Linux engine 7z to a private Hugging Face dataset ($0) |
| 2 | StarCraft II | Linux AI package (no graphics) | **passed** round 1 (48/48 Medium+Hard); round 2 (Harder/VeryHard) final running | replays render on a PC; AI Arena entry needs the owner's account |
| 3 | Rocket League | **Windows PC** (game client) | planned: RLBot 1.68 on PyPI (offline/private matches) | owner's PC: install RLBot, run our bot vs Psyonix bots; the bot can be written here |
| 4 | Zero-K | Linux engine | **blocked** like BAR (same engine family) | reuse BAR's engine route |
| 5 | Xonotic | Linux dedicated server + client on Xvfb | planned: release zip reachable (1.24 GB) | none: next to verify here |
| 6 | Veloren | Linux server + Rust bot client | planned: weekly Linux build reachable | none: verify CPU/RAM on 4 cores |
| 7 | Dota 2 | Windows PC / Steam | planned: official Lua bot scripting documented | owner's PC (Steam client); Lua bot written here |

Rules that apply to all of them: official interfaces only; bots only where allowed (local servers,
private lobbies, offline matches, bot ladders); every online entry or anything that costs money needs
the owner; nothing commercial is published as an official ModelHub model.
