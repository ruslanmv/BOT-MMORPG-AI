# PC control: an AI coder sees and drives game windows (remote training)

On 2026-12-24 the Windows PC worker ran Dota 2 lobbies, kept BAR matches off screen and checked games by looking at
screenshots, all from a Claude Code session. The owner asked for the same ability for **any** AI coder (Claude,
Codex, Gemini, Cursor, or any vision model behind **OllaBridge**). This is it.

## The tools

MCP connector `bot-mmorpg-dev` (works in every assistant that loads `.mcp.json`):

| Tool | What it does |
|---|---|
| `pc_windows` | Game windows this PC allows (`game_profiles/permissions.json`, plus any game the owner names with `BOTMMO_PC_GAMES`), with `input_allowed`. Private apps never appear. |
| `pc_screenshot` | One frame of a game window's **own pixels** (Windows Graphics Capture; windows in front never appear, cursor hidden), returned as an image. |
| `pc_click` | Left, right or middle click (or double click) at (x, y) in the last screenshot's pixels. Needs a `why`. |
| `pc_key` | Tap one key: a-z, 0-9, enter, escape, tab, space, arrows, shift, ctrl, f1-f12 and more. Never Alt or the Windows key. |
| `pc_hold` | Hold keys together for up to 10 s, e.g. `w+shift` for 2 s to run forward. |
| `pc_mouse` | `look`: turn the camera with a relative mouse move; `scroll`: the wheel; `drag`: press, move, release. |
| `pc_move_window` | Move a game window, e.g. `-3000,0` keeps a fast AI match off screen while another game is filmed. |
| `system_health` | Check the machine is not full before starting more work. |

The loop: `pc_windows` → `pc_screenshot` → decide → `pc_click` / `pc_key` → `pc_screenshot` to check.

Command line, same functions: `python devtools/pc_control/control.py windows | screenshot game.exe | click game.exe X Y [--button right] [--double] | key game.exe enter | hold game.exe w+shift 2 | mouse game.exe 400 0 | scroll game.exe -3 | drag game.exe X1 Y1 X2 Y2 | move game.exe -3000 0`.

Every input goes to the game window only while it is in front: if another window keeps the focus, nothing is sent.
Keys go with their hardware scan codes too, so games that read DirectInput get them.

## Any game (owner, 2026-12-26)

On the PC, the owner sets once (System > Environment variables, or in the terminal before starting Claude):

```
BOTMMO_PC_CONTROL=1                      input on (off by default)
BOTMMO_PC_GAMES=Hades.exe,celeste.exe    the games this PC may drive; * = every window that is not a private app
```

What each game allows lives in **one file for all games: `game_profiles/permissions.json`** (six separate
abilities: record, train, infer, simulate, execute, publish; levels yes / ask / owner / no). The pc tools use
`record` for screenshots and `execute` for keys and mouse. `ask` = the owner names the game with `BOTMMO_PC_GAMES`
(or `*`); `owner` = only the exact name counts. A player can add their own games in
`~/.config/botmmo/permissions.json` (or `BOTMMO_PERMISSIONS`) without changing code.

- **Private apps** (`policy.json` "private": browsers, chat, mail, file explorer, terminals, password managers,
  launchers' web pages, Claude itself) are never seen or driven, even with `*`.
- **Games whose rules forbid bots** (execute `"owner"`: Genshin Impact, GTA V and their launchers) only when the owner
  names that exact game, e.g. `BOTMMO_PC_GAMES=GenshinImpact.exe` (`*` never includes them). The owner's own account
  and risk: HoYoverse and Rockstar can ban accounts that use programs. Single player only (never co-op, GTA Online or
  anything with other players), never a purchase, never chat. Never work around the game's protection: if the game
  ignores the keys, stop. (Genshin Impact reads input only from programs running as administrator, like the game
  itself: start the PC worker's terminal with "Run as administrator". That is Windows' rule, not a workaround.)
- **Never** (record and execute `"no"`: Fortnite, Apex Legends, Guild Wars 2, Warframe, Path of Exile, ...):
  competitive or anti-cheat-heavy online games. Nothing touches them, not even screenshots.

## Teach by walking a route: "walk from A to B, film it, make a model"

1. Find the route slowly, with the pc_* tools: screenshot → `pc_hold` / `pc_mouse look` → screenshot … until the
   goal is reached. Write the steps into a route file (`devtools/pc_control/routes/example_walk.json` shows the format).
   This slow first try is not the training video: it stops after every step.
2. Film it smoothly, many times, each a little different:
   ```
   python devtools/pc_control/route_walk.py --exe GenshinImpact.exe --route routes/my_walk.json --out E:/rec/genshin/walk01.mp4 --vary 1
   ```
   It plays the whole route in one go (steady holds, smooth camera turns) while `game_record.py --inputs` films the
   window at 30 fps and records every key and mouse move: the same files as the owner's own play, with exact labels.
   It saves `walk01.end.png`: look at it to check the walk reached the goal; throw away takes that did not.
   `--vary 1` changes holds and turns a little and sometimes starts looking the wrong way and turns back, which
   teaches recovery. Do 20 takes, teleporting back to the start between them; `--dry-run` prints a take first.
3. Make the dataset and train exactly as for the owner's own recordings (next section).
4. Test the model with ▶ Play in the app on new starts, counting arrivals like the test rules.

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

- **Allowed games only.** Games `game_profiles/permissions.json` allows, plus those the owner names on that PC; private apps (browser,
  chat, mail, the owner's desktop) are always refused. That protects the owner's privacy.
- **Only the game in front.** Input is sent only while the game window has the focus.
- **Games whose rules forbid bots** only when the owner names them exactly, on their own account and risk, single
  player only (see "Any game"). **Never list**: competitive or anti-cheat-heavy online games; nothing touches them.
- **Off by default.** Input works only when the owner sets `BOTMMO_PC_CONTROL=1` on that PC.
- **Logged.** Every screenshot, move, click and key goes to `.dev-data/pc_control/audit.jsonl` with its `why`.
- No memory reading, no injection, no anti-cheat bypass, no matchmaking or ranked play, no purchases, no chat.

## Adding a game

1. Check its rights category (`devtools/next_games/rights.py`) and whether its rules allow bots.
2. Add the game to `game_profiles/permissions.json` with its `executables` and its levels: `record`, `execute`
   (`yes` only if bots or local bot lobbies are allowed; write the `scope`), `owner` if its rules forbid bots,
   `no` for competitive games with anti-cheat.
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

