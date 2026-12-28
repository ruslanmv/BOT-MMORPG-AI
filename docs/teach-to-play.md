# 🎮 Teach it to play (CarRacing first)

> **Newest state (2026-12-25), "I'm the teacher" for any game:** every key and mouse button (97) is recorded, only from
> your game window; the AI learns from all your recordings of that game, points and clicks, turns the camera, and you
> find your recordings and AIs again after a restart. Details, tests and limits: `docs/mmorpg-production-review.md`.
> Where a section below differs (fixed key layouts, 15 moves, one recording per AI), the newer page is right.

The app could already **make** models (AutoTeach) and **play** downloaded playable models (▶ Play). This joins the
two: a player teaches an AI to drive, trains it, tests it and presses ▶ Play, all inside the app, on their own PC.
Everything is additive: My models, Download models, AutoTeach and ▶ Play work exactly as before.

Where: **Premium AutoTeach → "What should your AI learn?" → 🎮 To play the game** (one place, one question;
"👀 To see the game" is the unchanged AutoTeach flow). Screen: `tauri-ui/js/teachplay.js`. Backend:
`src/bot_mmorpg/plugins/gameplay/teach_play.py`.

## The four steps

| Step | What happens | Code / route |
|---|---|---|
| 1 Teach | The game's built-in teacher drives new CarRacing tracks off-screen; every 2nd picture is saved with its steering (5 moves). Short random pushes off the line (not saved) show how to recover. Labels: `teacher_simulator`. Effort: quick 12 / balanced 24 / thorough 40 tracks. | `POST /premium/play/teach/record` |
| 2 Train | The app shows a normal AutoTeach plan for that recording; training starts **only with that plan's approved hash**, and the usual evaluation gate decides. Nothing new here. | existing `POST /premium/plan`, `POST /premium/jobs` |
| 3 Driving test | The trained model drives 5 tracks it never saw through the same ControlLoop as ▶ Play, against driving straight. **Rule (pre-declared, the G05 rule):** track covered ≥ straight + 0.25 and ≥ 0.40, time on grass ≤ 0.25. The result is written as `play_manifest.json` (`play-package.v1`, `origin: "mine"`) next to the model. | `POST /premium/play/teach/test` |
| 4 ▶ Play | Own models whose driving test passed join ▶ Play (policy `mine:<job>`), in their own game window, ■ Stop any time. | `packages.register_mine`, existing `/premium/play/start` |

Status for the screen: `GET /premium/play/teach/status`; stop a running step: `POST /premium/play/teach/stop`.
All four teach routes are on the Rust `premium_api` allowlist; record/test/stop need the token like Start/Stop.

## Safety and rules kept
- Free, offline game only (CarRacing-v3, Gymnasium, MIT). The app never installs games; without the game,
  ▶ Play shows "Get the game first".
- Own models are never uploaded or published. Downloaded packages still need the approved list; an own
  model only needs its own passed driving test, written by the app.
- Training uses the existing plan hash check and gate (not loosened). Bundles load with `weights_only`.
- Old models, the default architecture and every existing screen stay unchanged.

## Not yet (next)
- Correction rounds (you take over when it errs; those moments are added), the biggest quality gain.
- The same path for SuperTuxKart, FlightGear and Miniworld (each needs its teacher and test rule).
- Remembering a running training job across an app restart on this screen (the job itself keeps running).

Tests: `tests/test_teach_play.py` (fake CarRacing in CI: recording, plan, rule, own-model Play, routes, UI).

## First real end-to-end run (2026-12-24, this sandbox, CPU only)
| Step | Result |
|---|---|
| 1 Teach (balanced, 24 new tracks) | 9,989 pictures, all 5 moves present, dataset check OK (no duplicates, no issues), ~4 min |
| 2 Train (plan `08f91fd43882`, balanced, MobileNetV3, via `/premium/plan` + `/premium/jobs`) | gate **accepted**: 84% of held-out pictures right (always the most common move: 37%); state `review_ready` (registered for review, not activated); ~2 h 15 min on 4 CPU cores |
| 3 Driving test (5 new tracks) | **PASS**: track covered **0.617**, grass 0.00 (driving straight 0.115, grass 0.61) |
| 4 ▶ Play | `mine:job_a6e4845d6f1f` registered; started, drove in its window, ■ Stop ended it cleanly |
A bug found by this run and fixed: a passed training job ends in `review_ready`, not `accepted`; the screen now uses the
same job states as the Premium screen (regression test added). Screenshot: `docs/images/teach-to-play.png`.

## 🙋 "I'm the teacher" (any PC game), added 2026-12-24
The default way to teach. The game is the one chosen when the app was set up (header pill / `selected_game_preset`):
it is shown, never asked again ("change" lets the player type another). The CarRacing teacher is now the small
"practice game" link.
- **Teach:** after a 5-second countdown, the app records the screen (Settings → Screen; the real screen size,
  `frame_source.primary_screen_region`) and which of **W A S D + Space** the player holds on their own keyboard
  (`scripts/getkeys.key_check`, as Teach/Record), 10 times a second, 2/5/10 minutes (≥ 30 s). Moves: none, forward,
  back, left, right, forward-left, forward-right, jump. Provenance `human_recorded`. Code: `plugins/gameplay/teach_me.py`.
- **Never:** keys sent to the game, game memory read, anything uploaded. Consoles on a capture card are refused
  (HDMI has no controller buttons). Route: the same `POST /premium/play/teach/record` with `teacher: "me"`.
- **Train:** the same hash-approved plan and gate.
- **Check:** "copies your moves on X% of pictures it never saw (always your most common key: Y%)": honestly a picture
  check only, because there is no tested player for that game.
- **▶ Play my game** (owner, 2026-12-24: "be allowed to press keys in your own game"; the app runs any game, local
  or online, on the player's own PC at their own responsibility; **no game restriction or game list of any kind**).
  The player's own "I'm the teacher" AI (dataset `me-*`, training check passed) looks at the screen and presses only
  W A S D / Space with the app's existing key sending (`scripts/directkeys`, as Run Bot). Code: `plugins/gameplay/run_mine.py`,
  route `POST /premium/play/teach/run` (■ Stop: `/premium/play/teach/stop`). Built in for every game alike:
  keys go only to the window the player named while it is in front (anything else pauses and releases all keys, so
  it never types into other apps); ■ Stop and a time limit (≤ 30 min); every key released on stop or error; one
  responsibility tick ("many online games forbid bots and can ban your account"). Nothing hides that a program
  presses the keys, and no game memory is read. Our developer sessions still never send bot input into online games
  that forbid bots (CLAUDE.md); that is about our own testing, not the product.
Bugs found while building it and fixed (regression tests): capture sources must be opened before reading; the
screen region was a fixed (0, 0, 1920, 1080), which `grab_screen` reads as 1921x1081 and fails (also fixed for AutoTeach's
picture collection).

## MMORPG key layout (2026-12-24; owner priority: train MMORPG models)
"I'm the teacher" has a **Keys** choice: `W A S D + Space` (8 moves) or **MMORPG** (15 moves: the same 8 plus skills
1-5, Tab = target_nearest, E = interact: the names and default keys of the app's "extended" action space). The MMORPG layout is the default when the app's game preset is an MMORPG
(`action_space` "combat" or "extended": Genshin Impact, World of Warcraft, FFXIV, Guild Wars 2, Lost Ark, …).
Recording: a skill key wins over walking, then Tab, then E, then Space, then movement (`teach_me.keys_to_move`);
Tab is read on Windows (it is not in Teach/Record's key list). Playing: skills, Tab and E are **tapped** (movement
keys let go, the key pressed and released), movement is held as before (`run_mine.TAPS`). Next (docs/TODO.md):
mouse/camera, aligned with the PC worker's `devtools/pc_control/recording_to_dataset.py`.

## MMORPG trainer in the app (2026-12-24)
An "I'm the teacher" recording made with the **MMORPG** layout now trains with the PC worker's
`ai_training/mmorpg_trainer.py` (many actions at once + the mouse), from the app screen:
- **Recording** also saves, per picture, the app's multi-key MMORPG actions (`config/key_maps.py`, "extended" space)
  and the 10-value mouse block (`scripts/mouse_capture.py` + `normalize_mouse_vector`), as `<ep>.actions.npz` /
  `<ep>.mouse.npz` with `mmorpg_actions` in the manifest: the same format as `devtools/pc_control/recording_to_dataset.py`.
- **Train:** `POST /premium/play/teach/mmo_plan` shows the plan (game, recording, mobilenet_v3, epochs by effort:
  quick 6 / balanced 15 / thorough 25) with its sha256; `POST /premium/play/teach/mmo_train` starts it **only with the
  approved hash** (a changed plan is refused). Code: `plugins/gameplay/teach_mmo.py`.
- **Check:** the trainer's own honest test (held-out recordings vs "always do the usual", micro- and macro-F1);
  accepted models are exported and registered in ModelHub as `testing`, never activated.
- **▶ Play with many keys and the mouse** (`run_mine.MultiPlayer`): an MMORPG model that passed its test
  (`premium/mmorpg_runs/<run>`, referenced as `mmo:<run>`) presses every action it switches on with its key from the
  shared key map: movement-like actions (move, sprint, crouch, jump, autorun, swim, block) are held while on; skills,
  interact, targeting and attacks are tapped once when they turn on (LMB/RMB attacks are clicks). The mouse block moves
  the cursor (dx/dy as a fraction of the screen, at most 40 px per decision) and holds left/right/middle buttons; scroll
  too. Keys the sender cannot press (e.g. NumLock) are skipped. Same safety as every model: only while the named window
  is in front, ■ Stop, time limit, every key and button released on stop or error. Only the player's own models.
Tests: `tests/test_teach_play.py` (format read back by the trainer, plan hash, routes, a real 1-epoch run).

## Real-window check (2026-12-24)
`devtools/play/real_keys_check.py` runs ▶ Play my game's real key path in **Flare** (free, GPL) under Xvfb: real pynput
key presses, the real front-window check, an MMORPG-style model output (walk forward-right, skill 1 now and then).
Result **PASS**: with Flare in front 5 key presses, the character left the start stone and the map scrolled (screen
change 22.1); with another window in front, 0 keys. It found one bug, fixed with a regression test: without a window
manager `xdotool getactivewindow` fails, so Play stayed paused forever; it now falls back to the window with keyboard
focus. Picture: `docs/images/play-my-game-flare-check.png`. Still to do on the owner's Windows PC (SendInput path).

## Full MMORPG chain check in Flare (2026-12-24)
`devtools/play/mmorpg_chain_check.py` runs the whole in-app chain on Linux with nothing faked: "I'm the teacher"
recording (real screen capture, the real pynput key listener, real mouse capture), the MMORPG trainer behind the
approved plan hash, then ▶ Play my game with real keys. The "player" is a script with a rule the AI can see: inventory
closed → walk forward (W) + tap Tab; inventory open → walk back (S) + tap Space.
- **Recorded** 1,496 pictures in 150 s (W, S, Space and Tab all captured). **Trained** (quick, 6 epochs, CPU):
  accepted, held-out micro-F1 **0.94** vs **0.30** for "always do the usual" (macro 0.56 vs 0.09).
- **Played: PASS.** Panel closed → it held W; panel open → it held S (state read from the screen).
- **Three bugs found and fixed (regression tests):** the Linux key listener never saw Space (no `.char` in pynput) or
  Tab; the mouse had no dead zone, so "mouse still" (0.5 ± noise) became ~25 px of drift per decision and the cursor
  wandered onto the toolbar; now moves under 4 % of the screen per decision (and tiny scrolls) are ignored.
- **Honest limit:** after walking 12 s in one direction (further than the 6 s phases it learned from) it said "idle"
  with the panel open: a small model taught for 150 s also learns *where* things happened. Teach longer and in more
  places for real games.

## 🧗 Get unstuck (a switch, off at first)

In **▶ Play my game** you can tick "Get unstuck". If your AI walks against a wall for four seconds, it steps back, goes
around and plays on. It only uses keys you taught it. After four tries it stops trying and asks you for help.

For developers: `gameplay/unstuck.py`. It compares pictures half a second apart, without the middle (the hero keeps running
there), and learns how much a normal walk moves the picture in this game. Check with real pictures:
`devtools/unstuck/check_luanti.py`. Rule written first: at least 9 of 10 walls noticed and no false alarm in three walks.
Two worlds (100201, 100202): **10 of 10 walls after 4.8 seconds, 0 false alarms** in each. Between the two runs the limit for
"standing still" went from 1.2 to 0.3, because a walk over plain grass moves the picture by only 0.5 to 0.8.

Not tested yet: whether it always gets out of a corner, and games with moving water, snow or a busy screen around the edge.
There it may miss that it is stuck.

## 🧪 Drink a potion (a switch, off at first)

Tick "Drink a potion when health is low" and click **Show it my health bar**. Click your game with full health: the app takes
one picture. Draw a box around the bar, choose your potion key and save. You do this once for each game.

While your AI plays, the app presses that key when health drops below half (you can change it). It waits 10 seconds between
potions. If three in a row don't help, it stops and tells you. When it can't see the bar (a menu, a loading screen), it
presses nothing. The picture stays on your PC and is thrown away; only the place of the bar is saved.

For developers: `gameplay/health_bar.py`; no game memory is read. Checked in a real game (Flare) where the true health is
known: `devtools/health_bar/check_flare.py`. Rule written first: nine readings, each at most 5 points off.
- Run 1 failed (13 points): the golden frame around the bar counted as health. Now the app finds the coloured part itself.
- Run 2 failed (9 points at the lowest level): the test's fault. The hero healed before the picture was taken.
- Run 3 passed: **at most 1 point off**, on the red bar and on the blue one that was not used while fixing.

Not tested yet: round health globes (many action games have them), hearts, bars in other real games, and drinking a real
potion in a real game. Bars that are full in a very dark colour are refused.

## 📋 Your session

After each run you see what happened: how long your AI played, how often you took over, how many potions it used and how often it
got stuck. If you took over often, record more play in those places and train again.

## 💾 Save recordings on another drive (optional)

Recordings can be big. In **Settings → Recordings drive** you can pick a folder on another drive, for example
an external USB3 or SSD drive. Pick the drive, check the folder (for example `E:\botmmo-recordings`) and press
**Use this folder**.

- Only **new** recordings go there. Old recordings stay where they are and still show up.
- Nothing is moved or deleted.
- Drive unplugged? The app saves in the normal folder and tells you.
- **Back to default** goes back to the normal folder.
- The app checks the folder first: it must be a full path, not a system folder, writable, with at least 2 GB free.

For developers: `ai_training/storage.py` (setting in `<data_root>/premium/storage.json`, new recordings in
`<folder>/datasets`), routes `GET/POST /premium/storage`, UI `tauri-ui/js/storage-settings.js`. One AI trains on
recordings from one folder. Tests: `tests/test_recordings_storage.py`.
