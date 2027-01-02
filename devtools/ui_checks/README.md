# UI checks (development only)

Playwright scripts that drive the real launcher UI (`tauri-ui/index.html`) in Chromium
with a mocked Tauri bridge talking to a real AutoTeach sidecar. Used for screenshots,
end-to-end checks and README pictures. Run from the repository root; output goes to
`$OUT` (default `/tmp/ui-checks`).

```bash
# 1) a sidecar on a fresh data root (token "tok", port 8798)
PYTHONPATH=$PWD/src:$PWD .venv/bin/python devtools/ui_checks/premium_sidecar.py /tmp/ui-root tok 8798 &
# 2) a script: node <script> SIDECAR_URL TOKEN REPO_ROOT [extra]
OUT=/tmp/ui-checks node devtools/ui_checks/readme_shots.js http://127.0.0.1:8798 tok "$PWD"
```

| Script | What it does |
|---|---|
| `bridge.js` | Shared helper: opens the UI with `window.__TAURI__.invoke('premium_api')` forwarded to the sidecar |
| `premium_sidecar.py` | Minimal sidecar app with the `/premium/*` router (`ROOT TOKEN PORT`) |
| `label_sidecar.py` | Sidecar variant used for the labelling screen |
| `ai_settings.js` | Settings → AI Provider and AI Teacher, with made-up answers: pairing, Online / On this PC, Gemini, test button, default values, one Save. |
| `robot_chat.js` | AI Strategist: the chat with our animated robot, with made-up answers. Moods, memory, errors, New chat, small window. |
| `launcher_shots.js` | README pictures of the launcher with example data: Dashboard, Teach, Run Bot, Settings (OllaBridge pairing and model choice). Run with `CLEAN_SHOTS=1` |
| `howto_record.js` | Films the real app for the beginner videos (1920x1080, 30 pictures a second, `events.json` with every click); usage in the file |
| `readme_shots.js` | README pictures: Premium steps 1-3 + a real training run + ModelHub store (Test worlds) |
| `online_store.js` | The online game store with the real sidecar (`store_sidecar.py`) and a list from a folder: new game without a new app, covers, search, download, My games, update, offline, bad list |
| `mstore.js` | ModelHub → Download models end to end (search, filters, details, download, Try it); extra arg: an image |
| `up_next_check.js` | Watch page: similar videos first, the card at the end, "Play next"; serve `docs/` on port 8815 first |
| `tabs.js` | Screenshot of every original tab (regression check) |
| `click_all_buttons.js` | Clicks every original button and reports page errors (no-regression check) |
| `bot_capture_ui.js` | Settings → Capture card with a simulated device list |
| `game_knowledge_ui.js` | Settings → Game knowledge with a pretend WebClone: hidden without it, save, ask, plan help, wiki text is never HTML |
| `recordings_drive_ui.js` | Settings → Recordings: pick a pretend USB drive, unplug it, go back to this PC |
| `bot_labels_ui.js` | Labelling screen (tag pictures with 1, 2, 3) |
| `bot_signin_e2e.js` + `bot_fake_ob.py` | Optional "Sign in with OllaBridge" against a local fake OllaBridge |
| `recipe_tips.js` | Premium setup: the "Tips for your type of game" box (suggestions learned from our tested models) |
| `setup_sidecar.py` | Sidecar with real labeling recordings for the Setup panel (one ready, one needing labels, one for another game; `--empty` for none) |
| `setup_panel.js` | Setup panel screenshots at 1366x768 and 1920x1080 + "does the start button fit" (args: `... PREFIX`) |
| `setup_checks.js` | Setup panel checks: presets, keyboard, recordings, plan invalidation, advanced settings, game tips, cloud consent, simulator, empty list, approve |
| `games_shot.js` | The site's Game Library page (`docs/games.html`): full screenshot, filters, broken images; serve `docs/` first: `python3 -m http.server 8790 --directory docs` |

The app's own tutorial video recorder is `devtools/sim_games/tutorial_video.js`.


Game Library checks: `game_library_check.js` (cards, store pages, media) and `game_library_banner_check.js` (rotating Featured banner, desktop + iPhone 13); serve `docs/` on port 8765 first.

Website privacy check: `consent_ui.js <screenshot folder>` (no server needed): nothing from Google before OK, No and OK look the same, the choice can be changed, all pages on a phone.
