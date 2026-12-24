# PC control: an AI coder sees and drives game windows (remote training)

On 2026-12-24 the Windows PC worker ran Dota 2 lobbies, kept BAR matches off screen and checked games by looking at
screenshots, all from a Claude Code session. The owner asked for the same ability for **any** AI coder (Claude,
Codex, Gemini, Cursor, or any vision model behind **OllaBridge**). This is it.

## The tools

MCP connector `bot-mmorpg-dev` (works in every assistant that loads `.mcp.json`):

| Tool | What it does |
|---|---|
| `pc_windows` | Game windows that `devtools/pc_control/policy.json` lists, with `input_allowed`. Other apps stay private. |
| `pc_screenshot` | One frame of a game window's **own pixels** (Windows Graphics Capture; windows in front never appear, cursor hidden), returned as an image. |
| `pc_click` | Left click at (x, y) in the last screenshot's pixels. Needs a `why`. |
| `pc_key` | One plain key (enter, escape, tab, space, arrows, a-z, 0-9). No Ctrl/Alt/Win shortcuts. |
| `pc_move_window` | Move a game window, e.g. `-3000,0` keeps a fast AI match off screen while another game is filmed. |
| `system_health` | Check the machine is not full before starting more work. |

The loop: `pc_windows` → `pc_screenshot` → decide → `pc_click` / `pc_key` → `pc_screenshot` to check.

Command line, same functions: `python devtools/pc_control/control.py windows | screenshot dota2.exe | click dota2.exe X Y | key dota2.exe enter | move spring.exe -3000 0`.

## Any vision model through OllaBridge

`devtools/pc_control/vision_agent.py` runs the loop with a model behind OllaBridge (Cloud or Local): screenshot →
the model answers with ONE JSON action → `control.py` does it (all guards apply) → repeat.

```
.venv python devtools/pc_control/vision_agent.py --exe dota2.exe --recipe dota2_local_bot_lobby --model <vision model> --dry-run
.venv python devtools/pc_control/vision_agent.py --exe dota2.exe --recipe dota2_local_bot_lobby --model <vision model>
```

- Pick a model that really reads images: `ollabridge_preflight` reports `image_input: verified`.
- Always `--dry-run` first with a new model or recipe: it asks the model and prints the actions without clicking.
- Recipes (goals that describe each screen) live in `devtools/pc_control/recipes.json`. Add one when you automate a
  new menu path, written from what you saw on screen.
- Every run is logged to `.dev-data/pc_control/vision_runs.jsonl`; every action to `.dev-data/pc_control/audit.jsonl`.
- Status 2026-12-24: the loop is tested with a fake model; no live run yet. This PC has no OllaBridge Cloud
  credential and its local Ollama has text models only. A live run needs the owner's OllaBridge sign-in (Premium tab)
  or a local vision model.

## Safety rules (built in, not optional)

- **Listed games only.** Screenshots only of executables in `policy.json` (`capture` or `input`); every other window
  (browser, chat, the owner's desktop) is refused. That protects the owner's privacy.
- **Input only where bots are allowed**: local bot lobbies (Dota 2 menus; heroes are played by Valve's bot API), our
  own offline AI matches (BAR). Capture-only games (StarCraft II, 0 A.D., FlightGear, Veloren, Rocket League) get
  screenshots, never clicks.
- **Never list**: Genshin Impact, Guild Wars 2, GTA V/Online and other online games whose rules forbid bots or that
  run anti-cheat. Nothing touches them, not even screenshots. For those, research is capture-only from the owner's
  own recordings (`game_record.py`), never automated play.
- **Off by default.** Input works only when the owner sets `BOTMMO_PC_CONTROL=1` on that PC.
- **Logged.** Every screenshot, move, click and key goes to `.dev-data/pc_control/audit.jsonl` with its `why`.
- No memory reading, no injection, no anti-cheat bypass, no matchmaking or ranked play, no purchases, no chat.

## Adding a game

1. Check its rights category (`devtools/next_games/rights.py`) and whether its rules allow bots.
2. Add the executable to `policy.json`: `capture` for screenshots only, `input` only if bots or local bot lobbies
   are allowed (write the `scope`), `never` if its rules forbid bots.
3. Write a recipe in `recipes.json` from what the screens look like, test it with `--dry-run`, then for real.
4. Add a test line in `tests/test_pc_control.py`.

## Recording the owner's own play as training data

For games where the owner plays and the model learns from it (the base program's way: picture in, action out):

1. `python devtools/windows_pc/game_record.py --title "<window title>" --exe <game.exe> --seconds 600 --inputs --out E:/rec/<game>/play1.mp4`
   films the game window and, at the same time, records the owner's mouse and keys (`play1.inputs.npz`, same values
   as `collect_data.py --mouse`) only while the game window is in front. The game must be on the policy's capture or
   input list; the never list is refused.
2. `.venv/Scripts/python devtools/pc_control/recording_to_dataset.py E:/rec/<game>/play1.mp4 --dataset <game>-play --game <game_id>`
   adds the recording to an AutoTeach dataset (`.dev-data/datasets/<game>-play`), ready for the trainer. Record at
   least 3 sessions: the dataset check needs 3 episodes for separate train, validation and test sets.
3. For an MMORPG, add the action labels: `--space extended` (73 actions: movement, 20 skills, combat, targeting,
   camera, UI) or `--space combat` (48), or `--keymap devtools/pc_control/keymaps/<game>.json` when the player rebound
   keys. Copy `example_mmorpg.json`, change only the rebound actions, and set `camera_button` to the mouse button that
   turns the camera in that game (often RMB). The output gets `episodes/<episode>.actions.npz` (one row per frame, 1 for
   each action held) and the key map in `manifest.json`, including keys bound to two actions (`ambiguous`).
4. Train: `.venv/Scripts/python -m bot_mmorpg.plugins.ai_training.mmorpg_trainer --data-root .dev-data --dataset <game>-play --game <game_id> --epochs 15 --register`.
   It uses the GPU when there is one, splits by recording (a recording is never in two splits), tests once on the
   held-out recordings, and keeps the model only if it beats "always do what is usual" (learned from the training
   recordings) in micro- and macro-F1. A passing model becomes a ModelHub `testing` candidate; nothing is activated.

