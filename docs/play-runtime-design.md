# Play runtime: download a model, click ▶ Play, watch our AI play (design, 2026-12-21)

**Owner request (2026-12-21):** redo the models so they can *play*, not only watch, and add a runtime: after
downloading a model the player clicks **Play** and sees our AI play the game.

This design is additive. Today's perception models, the store, the approved list and every gate stay as they are.

**Owner decisions (2026-12-21):** models that already work are **not redone**. ▶ Play is applied **only where the
gameplay already works** (a closed-loop test passed): CarRacing and the FlightGear pilot first. Other games get ▶ Play
only after their own play test passes. The runtime is optimized for **gameplay** (the gate is the game outcome, not
picture accuracy) and must stay real-time on CPU (published models run in under 10 ms per picture, p95, one thread;
the control loop stops safely if a decision is slower than allowed).

## 1. Two kinds of model, two buttons

| Kind | What it does | Button | Today |
|---|---|---|---|
| **Watch model** (perception) | Looks at the screen and says what it sees ("dusk", "solarium", "ball in attack") | **👁 Watch AI** | 23 published (all current models) |
| **Play model** (policy) | Looks at the screen and **presses the controls** in a free offline game | **▶ Play** | 0 published; CarRacing and FlightGear passed closed-loop tests |

Every model card says which kind it is. A Watch model is never advertised as a player.

**New category: 🎮 Runnable (owner idea, 2026-12-21).** The Model Store, the Game Library and the approved list get a
third shelf next to ✅ Recommended and 🧪 Test worlds: **🎮 Runnable: the AI plays**. Only play packages with a passed
closed-loop test appear there, each with the ▶ Play button and its honest result ("covers 58% of the track; driving
straight covers 8%"). Approved-list field: `kind: "runnable"` (default `"watch"` for every existing entry, so nothing
already published changes). A runnable model can also be ✅ Recommended (good-looking game) or 🧪 Test world (retro
test game); the shelf shows both, with the badge.

## 2. What the player sees

1. **Model Store → Download** (unchanged).
2. On the model card: **▶ Play** (play models) or **👁 Watch AI** (watch models).
3. **Ready check:** is the game installed? Gym-based test games (CarRacing, LunarLander, highway-env, MetaDrive, Crafter,
   Miniworld, Football, MuJoCo) install into a separate local environment with one click ($0, pip). Real games
   (SuperTuxKart, FlightGear, Xonotic, …) show the official download link; we never bundle a game.
4. **Play:** the game opens in its own window, the AI plays it. A side panel shows live what the AI sees and does
   (steering bar, keys, confidence), a timer and the score. **■ Stop** (and Esc) always works: controls are released.
5. **Result card:** "AI covered 61% of the track. Driving straight: 8%. Random: 5%." The same honest comparison as the
   model card, plus an option to save a 30 s clip.

**Watch AI** (for watch models): pick a game window or screen area; the model labels it live with an overlay. No
input is ever sent. So every model already published becomes runnable, not only the new play models.

## 3. The play package (`play-package.v1`)

Published to Hugging Face like today (`ruslanmv/autoteach-<game>-play`), checked and pinned by `model_approve`:

- `model.pth` + `student_manifest.json` (as today; safe loading, `weights_only=True`)
- `play_manifest.json`:
  - `game_id` (must be on `ALLOWED_OFFLINE_GAMES`), `adapter` id + version (`gameplay-adapter.v1`)
  - `observation` (picture size, crop, frame stack), `action_space` (names, ranges, neutral values)
  - `controller`: `policy` (learned end to end) or `hybrid` (learned steering + simple speed rule), stated honestly
  - `safety`: max steps, max decision time, frozen-picture stop, watchdog
  - `evidence`: closed-loop results on **new seeds** vs baselines (straight / random / hands-off) and the teacher;
    the pre-declared pass rule and the verdict
  - `requirements`: game version, pip packages for gym-based games
- `evidence.mp4`: the AI really playing (closed loop), not a labelled recording

The app only shows ▶ Play when the package's game is allowlisted, the adapter exists in this app version, and the
evidence says PASS. Otherwise the card shows 👁 Watch AI only.

## 4. How a play model is made (factory "make play")

Reuses G04 (adapter + safe control loop), G05/G03 (drivers, closed-loop eval) and G07 (`PlayManager`):

1. **Teacher:** something that already plays: the game's built-in AI, a scripted driver/bot (ours), or a heuristic
   that reads game state (privileged, never shipped).
2. **Record** (picture → teacher's action) on training seeds.
3. **Train the student** (MobileNetV3 + action head; optional short frame stack).
4. **DAgger rounds:** the student drives, the teacher labels what it *should* have done, retrain (fixes drifting off).
5. **Closed-loop gate on new seeds:** must beat the best simple baseline by a pre-declared margin, with no safety
   stops; reported per seed. Frame accuracy never replaces game outcome.
6. **Publish** play package + evidence video; tutorial for good-looking games (owner rule).

## 5. Which current models can become players

| Game (current watch model) | Play task | Teacher | Status / phase |
|---|---|---|---|
| CarRacing | drive the track | track-following driver | **student passed (0.58 vs 0.08)** → P1 |
| FlightGear | steady flight / banking | classical autopilot | **pilot passed (G03)** → P1 |
| MetaDrive | drive in traffic | built-in IDM driver | earlier self-driving run → P2 |
| highway-env | change lanes safely | IDM / MOBIL | P2 |
| Google Research Football | play the match | our v1 rule controller / built-in AI | P2 |
| LunarLander | land on the pad | Gymnasium heuristic | failed 0/10 twice → P2 with more DAgger |
| Crafter, Miniworld, ViZDoom, KAZ | reach goal / survive | scripted bots | P2 |
| MuJoCo humanoid | stay up / walk | needs RL, no teacher | P3 (research) |
| Xonotic, OpenArena, Armagetron | move and fight on **our own local server** | built-in bots | P3: keyboard input into a local free game; allowlist review + owner OK first |
| Luanti, Veloren | walk / gather | scripted | P3 |
| Flare, OpenTTD, Endless Sky, SuperTux, Widelands | (screen/world recognisers) | — | stay **Watch**; OpenTTD/Endless Sky need their official AI/script APIs |
| SuperTuxKart | driving | — | **no more driving retries** (owner, 2026-12-19); stays Watch unless the owner says otherwise |

Never: input into online games whose rules forbid bots, commercial games (capture only), consoles, memory reading.

## 6. Phases

- **P1 (first) Play runtime + first two play packages:** ▶ Play / ■ Stop / result card in the Model Store on the existing G07
  backend (`plugins/gameplay/play.py`, `/play/*` routes, allowlisted in `src-tauri` `premium_api`); publish CarRacing
  and FlightGear play packages with closed-loop evidence videos.
- **P2 factory "make play"** for gym-API games (table above), one game per check-in, each with its own gate.
- **P3** local real games through keyboard input on our own servers, after allowlist review and the owner's OK.
- **Later, optional:** 👁 Watch AI live overlay for watch models (not needed now: those models already work as they are).

Each phase is its own PR into `ultimate`, with tests (Stop always releases controls, refused for non-allowlisted games,
no Play button without PASS evidence) and UI screenshots.

## Progress

- **2026-12-21: first runnable model.** `ruslanmv/autoteach-carracing-play` (🎮 Runnable, 🧪 test world): the G05 v1
  student, unchanged. `devtools/play/carracing_play.py run` replayed the 10 final-test tracks with the frozen model and
  **reproduced the final test exactly** (mean track covered 0.5781, grass 0.00); those runs are the package's
  `play-events.v1` logs. `package` builds `play_manifest.json` (play-package.v1, verdict PASS vs straight 0.084).
  Approved with `kind: "runnable"` (new optional field; `admin.py approve --kind runnable` checks the manifest says
  PASS; every other approved entry stays "watch"). Game Library: new 🎮 Runnable shelf (`#runShelf`).
  Re-run one final-test episode: `.dev-data/sims/venv-metadrive/bin/python devtools/play/carracing_play.py run
  --bundle <package> --seeds 301 --out out/ --video out/track301.mp4` (expect progress 0.57, grass 0.00).
- Next: ▶ Play / ■ Stop in the app's Model Store on the G07 backend; then the FlightGear pilot package.
- **2026-12-21: second runnable model.** `ruslanmv/autoteach-flightgear-play` (🎮 Runnable, ✅ public): the published
  banking model flying the ailerons in the G03 part-2 steady-flight task (recorded 9 flights: 0.570 vs hands-off 0.056,
  PASS). `devtools/play/flightgear_play.py run` re-flew seed 1 at each airport with per-step play-events.v1 and a screen
  recording: 0.542 / 0.615 / 0.543 vs recorded 0.611 / 0.568 / 0.662 (real time: close, not identical). Screen
  recording costs CPU and lowers the decision rate (KNUQ 0.464 with recording, 0.543 without), so Play runs without
  recording by default.

## Progress 2026-12-21: three runnable games play in the app

- ▶ Play now has players for **CarRacing, Miniworld and FlightGear** (`src/bot_mmorpg/plugins/gameplay/games/`).
- **📥 Install game**: CarRacing and Miniworld install with one click into the app's own Python (fixed list in
  `packages.GAMES`, route `POST /premium/play/install`, token required). FlightGear shows **🌐 Get the game ↗**
  (official site). Screenshot: `docs/images/model-store/store-install.png`.
- Friendlier texts: "🎮 Get the game first 👉", "⏳ Play is coming soon for this game", "✓ Game ready! Press ▶ Play."
- Checked end to end with the real downloaded packages:
  - Miniworld: rooms 1000 and 1007 reached the box in 47 and 36 steps, **exactly** the recorded test; room 2042 also reached.
  - FlightGear: the app player and the original test script give the same result under the same conditions
    (32% vs 38% wings level on seed 1, with 36 vs 31 samples). Both are below the recorded 57% because this sandbox
    drew FlightGear about 3x slower that day (31 samples per minute vs 90). The score depends on how fast the PC draws
    the game; the decision time limit for FlightGear is 2 s so slow PCs are not stopped early.
- **Simple card, as before** (owner, 2026-12-21): Download, then ✓ Installed + ▶ Play. If the game is missing, ▶ Play opens a small box: 📥 Install it for me / 🌐 Game website ↗ / Cancel (screenshot `docs/images/model-store/store-needgame.png`).
  shows ▶ Play at once and says the next step. Getting the game stays the player's choice: one
  click 📥 Install game where we can, or 🌐 Game page ↗ (official site) for every game.
