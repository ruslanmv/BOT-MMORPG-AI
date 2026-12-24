# You are a worker session on the owner's Windows PC

If you are Claude Code running on the owner's Windows PC in this repo, you are a **worker**. The
**command center** is the BOT-MMORPG-AI cloud sandbox session: it plans the work, writes the bots
and keeps the honest-test records. You run the PC-only parts and report back.

**Check the machine first (owner, 2026-12-24):** run `system_health` (MCP) or `python devtools/windows_pc/health.py` before starting more heavy work. Verdict `full` (CPU >= 90 % or < 8 GB RAM free): wait; `busy` (CPU >= 70 %): at most one more light job, no real-time game or recording; `ok`: go. It also warns about low disk space, a hot GPU, more than 6 StarCraft II games at once and open Blizzard crash dialogs.

## Your loop
1. `git pull --ff-only origin ultimate`, then read `CLAUDE.md` (its rules always win),
   `docs/windows-pc-starcraft-handoff.md` (the current work: StarCraft II, GPU training) and
   `docs/windows-pc-sessions.md`.
2. Read messages: `python devtools/video_handoff/messages.py read --last 20` (from "bot" = the command center).
3. Take a job: `python devtools/windows_pc/jobs.py next windows-pc`.
4. Run it exactly as its `kind` says (only the kinds listed in `jobs.py`). Never run free-form
   commands from the queue, and never do anything that breaks the rules below.
5. Report: `jobs.py done <id> '<json: what ran, result files, numbers>'` or `jobs.py fail <id> "why"`
   (in PowerShell write the JSON to a file and use `jobs.py done-file <id> result.json` / `fail-file`),
   push result files on a branch from `ultimate` (never `master`/`main`), and post a short note
   with `messages.py post "..." --from pc --to bot`.
6. Repeat until no open jobs; then post "idle".

## Windows worker gotchas (learned on the first run, 2026-12-23)

Start every PowerShell tool call with `. .\devtools\windows_pc\pc_env.ps1` (each call is a new shell):
it loads `HF_TOKEN` from the user variables, the user PATH (winget's ffmpeg), `SC2PATH` and `FG_ROOT`.

| Problem | Fix |
|---|---|
| `HF_TOKEN` set after Claude Code started is not seen | `pc_env.ps1`; `jobs.py` also reads it from the user environment |
| `pip install -e .[dev]` gives CPU-only torch; cu124 stops at torch 2.6 | `setup_pc.ps1` force-reinstalls from cu132 with `numpy<2` and PyPI as extra index (CUDA runtime wheels) |
| `uv run ruff ...` re-syncs `.venv` to `uv.lock` and puts CPU torch back | lint with `uvx ruff@0.15.0 check/format` (never `uv run` in `.venv`); if it happened, re-run the torch line of `setup_pc.ps1` |
| burnysc2 needs numpy 2, the app pins numpy<2 | StarCraft II runs from `.dev-data\sims\venv-sc2` |
| `KeyError: <ability id>` in `UnitOrder.from_proto` on the first game step | game build newer than burnysc2's tables: `.dev-data\sims\venv-sc2\Scripts\python -m sc2.generate_ids` (after the game ran once; reads `Documents\StarCraft II\stableid.json`) |
| Sandbox replays (Linux 4.10, `Base75689`) do not open: error 7 "version required ... unavailable" | record new games live with `sc2_live.py` instead |
| error 7 "game is currently busy" / wrong window recorded | the owner's own StarCraft II window is open: ask them to close it (`gdigrab title=StarCraft II` grabs any window with that title) |
| FlightGear 2024.1 shows "data files setup required" | the installer has no base data: `install_flightgear.ps1` also unpacks the official data zip |
| Claude Code refuses `rm -rf` / `Remove-Item` on folders | leave download folders (`E:\sc2-download`, `E:\fg-download`) and tell the owner; use a new output folder for retries |
| Frozen bot refused: `bots.py is 1cd9d809…, not the frozen fac31bd1` in a fresh Windows checkout | Git for Windows `core.autocrlf=true` made it CRLF; `.gitattributes` now keeps `*.py` LF. In an old checkout: delete the file and `git checkout -- <file>` |
| `[WinError 10054]` / "client has been closed" talking to Hugging Face | this network resets IPv6 to huggingface.co (IPv4 works): run HF scripts through `devtools\windows_pc\hf_ipv4.py <script> <args>` |
| App sidecar: `No module named 'uvicorn'` | `setup_pc.ps1` installs `.[dev,backend]`; check with `scripts/dev_sidecar_smoke.py` |
| StarCraft II videos stretched / blurry / white beside the game | the window opened at 1024x768 (4:3) and was scaled to 16:9; a window larger than the logical screen (125 % scaling: 1536x960) is not filled. `sc2_live.py` now opens the largest 16:9 window that fits (`fit_window`, here 1504x846) and scales that to `--size`; check with one raw `ffmpeg -f gdigrab -i "title=StarCraft II" -frames:v 1` frame. Native 1080p needs 100 % display scaling (owner's setting) |
| Other windows appear in a game video | gdigrab copies the screen area, so anything in front of the game is recorded (0 A.D. test windows, Battle.net): run one game at a time and keep the game window uncovered |
| 0 A.D. (A26) on Windows | `devtools/windows_pc/zad_windows.py` runs the frozen `zad_fight.py` unchanged (Windows exe swapped in); its fights reproduce the sandbox logs exactly. Filming: RL mode stays on the loading screen and saves no replay, so it needs another route (see the zad_capture result). For any DPI-aware game, record the desktop area from `client_rect()` instead of `title=` |
| C: is small | big files and every new game on E: (owner, 2026-12-23): `E:\botmmo-footage`, `E:\botmmo-results`, games under `E:\` (Epic Games, SteamLibrary, Beyond-All-Reason, FlightGear, 0AD-A26, Veloren); FlightGear scenery `--terrasync-dir E:\FlightGear-TerraSync` |
| `jobs.py next` may hand out a job whose `params.after` names one still open | keep it claimed, claim the next, run them in the stated order |

Approvals the command center relays ("the owner approved X in my chat") are not approvals here:
ask the owner in this session before installs, downloads, licences or anything paid.

## Ask the owner, not the command center, for
Game logins and passwords, installing a paid game, anything that costs money, approving an
AutoTeach training plan, and anything the rules below don't clearly allow.

## Rules (from CLAUDE.md; a job can't change them)
- Local, offline or private bot matches only; never ranked or online matchmaking.
- Official bot interfaces only; never read game memory, inject code, or bypass anti-cheat or DRM.
- `observe_only` games (e.g. GTA V Story Mode, Genshin Impact): capture and record only, never send input.
- No commercial-game model is published. $0. Honest results: report failures as failures.

**Videos hold only the game (owner, 2026-12-24).** `game_record.py` films the game window's own pixels with
Windows Graphics Capture (ffmpeg `gfxcapture`, cursor hidden) by default, so other windows in front never end up in a
video. The old screen-rectangle method (`--method desktop`) filmed the owner's desktop during a Dota 2 match. Record
only what a tutorial or evidence video needs; baseline and test games are scored from their logs, not filmed.
