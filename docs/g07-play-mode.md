# G07 — Play mode (backend, 2026-12-19)

**Goal:** in BOT-MMORPG-AI, pick a model, press **Play**, and the AI plays a free offline game;
**Stop** always works. Backend first; the button and the sidecar mount come after the owner's OK.

## What exists now
- `src/bot_mmorpg/plugins/gameplay/play.py`: `PlayManager` + `PlayPolicy`.
  - A policy can be registered only for a game on `ALLOWED_OFFLINE_GAMES`, only as `policy` or
    `hybrid` (never a baseline/teacher), and only with the evidence of its passed closed-loop test.
  - `start(policy_id, seed)` refuses online play and unknown policies, allows one run at a time, and
    runs the G04 `ControlLoop` (clamped actions, watchdog, frozen-picture stop, controls released on
    every exit, every step recorded in `<data>/play/<policy>-<time>.jsonl`) in a background thread.
  - `stop()` cancels the loop; if the game does not answer within the timeout it releases the
    controls itself. `status()` reports state, steps, reason and the game's own status.
- `src/bot_mmorpg/plugins/gameplay/api.py`: `make_play_router` → `GET /play/policies`,
  `GET /play/status`, `POST /play/start`, `POST /play/stop`. Controlling a game always needs the
  `x-auth-token` (also in development). **Not mounted in the sidecar yet.**
- `devtools/sim_games/play_carracing.py`: registers the **G05 CarRacing driver** (passed its
  pre-declared test: 0.58 of 10 unseen tracks, never on grass) and runs it end to end.
- Tests: `tests/test_gameplay_play.py` (allowlist, online refused, finish + release, Stop, Stop when
  the game hangs, watchdog, one run at a time, token).

## Checked end to end (2026-12-19)
Real CarRacing, seed 305: started through `PlayManager`, drove 140 steps (9.6% of the track, grass
0.00), Stop after 8 s → state `stopped`, reason `cancelled`; the event log ends with `release` then
`stop` (source `safety`).

## Next (needs the owner)
1. Mount the router in `modelhub/tauri.py`, add `/play/*` to the Rust `premium_api` allowlist.
2. A small "▶ Play" panel in ModelHub for models that have a play policy (title, evidence, Play,
   big Stop, live status), with a regression test that every original button still works.
3. Ship play policies only for free offline games, with their evidence; never for commercial or
   online games (observation only there).
