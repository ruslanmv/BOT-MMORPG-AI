# 🎮 Teach it to play (CarRacing first)

The app could already **make** models (AutoTeach) and **play** downloaded playable models (▶ Play). This joins the
two: a player teaches an AI to drive, trains it, tests it and presses ▶ Play, all inside the app, on their own PC.
Everything is additive: My models, Download models, AutoTeach and ▶ Play work exactly as before.

Where: **ModelHub → 🎮 Teach it to play** (`tauri-ui/js/teachplay.js`). Backend:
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
