# TODO: the plan for a stable release

Updated 2026-12-25. One list, one meaning: a box is ticked only when there is **proof** (a test, a green CI job or a
measured run). "Who" says who can do it: **AI** (a coding session), **PC** (the owner's Windows PC worker) or **owner**.

## How the app ships today
One Windows installer (about 232 MB) with everything inside: the app, its own Python, PyTorch, OpenCV and the training
code. Nothing else has to be downloaded to start. NVIDIA owners can switch to the faster GPU build in
Settings → System Tools. (The older "light installer + separate ML download" idea was dropped; it is in this file's
git history.) CI builds the installer on every merge into `ultimate`, installs it on a clean Windows machine, starts
the real app and checks it.

## Release gate: stable means every box here is ticked

### A. It installs and starts
- [x] The installer builds from `ultimate` (workflow "Build Windows Installer"; contents checked, silent install works).
- [x] The installed app starts and its backend answers (44 s on a clean CI machine, first start included).
- [x] The installed app has all its Windows input parts (`win32api` and the others; build of a44ffa2, 2026-12-25).
- [x] The installed app records, trains, checks and plays by itself (`selftest`: 119 s on the clean Windows machine; the
  AI reached 72 %, 85 % and 108 % of the example player in the three jobs, the rule is 50 %), closes cleanly and
  uninstalls. Runs on every merge.
- [ ] An update runs the new version's code. Found 2027-01-02: it did not. Our own Python code lies inside the
  unpacked Python, and an update never replaced that, so updated players kept the older code (new installs were fine).
  "Repair Runtime" had the same mistake and still said OK. Fixed; ticked when the CI job "Test Update over the last
  release" is green. It installs the last public version, adds a player's files, and updates. **AI**
- [ ] The same on a real gaming PC, with a player's real models, recordings, settings and GPU PyTorch. **PC**
- [x] The version is the same in the installer and in `/health` (checked in every build).
- [ ] Code signing, so Windows SmartScreen does not warn. Costs money, so it is the owner's decision. **owner**

### B. An MMORPG AI you can trust (record → train → check → ▶ Play)
See `docs/mmorpg-production-review.md` for what was wrong and what changed.
- [x] Every key and mouse button is recorded, also short taps; chat typing and other windows are left out (tests).
- [x] Training runs in its own process with an approved plan, can be stopped and stops early when it no longer improves.
- [x] The check is honest: moments from a separate part of the play, against a player who never looks at the picture.
- [x] Self-test passes on two new recordings (seeds 11 and 12, 2026-12-25).
- [x] Real Windows round trip: keys sent by the app arrive and are read back (`test_windows_reads_every_key_and_tells_ours_from_yours`,
  on GitHub's Windows machines since 2026-12-25).
- [ ] A real MMORPG on a real Windows PC: 10 minutes of the owner's play, train, ▶ Play for 5 minutes. **PC + owner**
- [ ] Longer goals (a whole quest): the first milestone failed twice in Flare (0/10); needs memory of the quest step. **AI**
  Plan (2026-12-26): a third-person practice world in Luanti, then memory, then Veloren:
  [open-world-rpg-blueprint.md](open-world-rpg-blueprint.md).

### C. Safe for players
- [x] Other web pages cannot reach the older launcher or the saved AI keys (issue #97), with a test of the real launcher.
- [x] Models load without running code from the file; downloads are checked against their approved fingerprint.
- [ ] The older recorder still saves pickled `.npy` recordings. The owner chose to leave it (2026-12); only open
  recordings you made yourself. "Teach it to play" uses the safe format.

### D. Quality checks stay green
- [x] CI: tests on Windows and Linux (Python 3.9-3.11), lint, security scan, Rust unit tests on Windows.
- [ ] CI uses action versions that run on Node 24 (changed 2026-12-25; tests and installer build use them). The release
  workflow uses them too, but it runs only at a real release: watch it then. **AI**
- [x] Every open GitHub issue answered; the fixed one (#97) closed (2026-12-25). Still open, waiting for a real-game test after
  the release or for players' answers: #8, #26, #27, #34, #93, #94, #188, #278.

### E. The release itself (owner)
1. Every box in A-D is ticked, or the owner accepts what is left in writing.
2. The owner merges `ultimate` into `master` and pushes a version tag; the release workflow builds and publishes it.
3. Install that exact file on one real PC and run the self-test before telling people about it.

4. After that release, put the maze explorer on the in-app list (older versions cannot load it): `admin.py approve
   ruslanmv/autoteach-luanti-maze --kind runnable --audience dev`. **AI**

## After the stable release
- Pretrained start weights and bigger pictures (256x144) on PCs with a good graphics card.
- 83 more playable models to reach 100 (17 of 41 today can play): `devtools/next_games/`.
- Several monitors at once, OBS virtual camera, Arduino input bridge, learning by trying (reinforcement learning).

## Notes for players about online games
The app works with every game, local or online, on your own PC and at your own responsibility.

- The app looks at the screen and presses keys. It does not read game memory, change game files or inject code.
- Many online games forbid automation and can ban your account, whatever tool is used. Read your game's rules.
- Anti-cheat systems may notice virtual input drivers (vJoy, Interception). The app has no anti-cheat bypass.

---

## Lessons from the Windows PC: what training and making models on the Windows PC taught us (2026-12-23/24)

**Status:** the open boxes come after the release gate above, unless they block it. **Source:** the Windows PC worker's first two days (StarCraft II, Beyond All
Reason, Dota 2, FlightGear, 0 A.D., Veloren on the owner's RTX 4080 PC). Each item is a problem we hit while training or
making a model, what we did about it now, and what the release still needs.

**Recording training data**

- [ ] **Mouse and keys from the owner's own play, on the PC tools too.** The app's recorder (`collect_data.py --mouse`)
  already saves the 10-value mouse vector; the PC tools filmed video only, so footage of real play had no labels to
  learn from. Done now: `devtools/pc_control/input_record.py` and `game_record.py --inputs` write
  `<video>.inputs.npz` (mouse `[x, y, dx, dy, vx, vy, lmb, rmb, mmb, scroll]` normalized to the game window, the base
  key list, a front/back flag) next to the video, only while the game window is in front. Also done:
  `devtools/pc_control/recording_to_dataset.py` turns video + `.inputs.npz` into the AutoTeach dataset (safe `.npz`,
  labels = the app's 9 keyboard slots, frames out of play masked, mouse block in `<episode>.mouse.npz`); checked with
  the app's own loader. MMORPG key maps also done (owner's choice, 2026-12-24): `src/bot_mmorpg/config/key_maps.py`
  labels each frame with the app's "extended" (73) or "combat" (48) MMORPG actions (skills, combat, targeting, camera,
  UI; multi-hot) from the held keys and mouse, with per-game rebinding (`devtools/pc_control/keymaps/*.json`) and a
  list of keys bound twice; the recorder now also records 0 - = ` Tab Shift Ctrl Alt Escape Enter F1-F12 Home End.
  Trainer also done (owner's go, 2026-12-24): `src/bot_mmorpg/plugins/ai_training/mmorpg_trainer.py` learns the
  multi-hot actions and the mouse block together (an existing architecture with `actions + 10` outputs, BCE on both),
  splits by recording, tests once on held-out recordings against a train-split "do what is usual" baseline (must beat
  it in micro- and macro-F1), exports a bundle and registers it as a ModelHub `testing` candidate. Checked on synthetic
  data (CPU tests; RTX 4080: 1,800 frames at 320x180 in 26 s); not yet on real recorded play. Still to do: record real
  play of an allowed game (3+ sessions), real key maps checked against each game's controls screen, a UI switch, and
  playback of the mouse head (`InferenceEngine.execute_mouse` exists for the legacy layout).
- [ ] **Film the game window, never a screen area.** The first Dota video showed the desktop and private windows because
  another window covered the game. Fixed: Windows Graphics Capture of the window itself (`--method window`, default).
  Release: the app's recorder should capture the same way.
- [ ] **Every result comes from the game's own record, not from the video.** Dota results are read from
  `console.<match>.log` (needs the `-console -condebug` launch option), BAR from its infolog and our widget, SC2 from the
  API. Release: one result reader per game, documented, so a model's score never depends on a person watching.

**Making the test honest**

- [ ] **A crash must count as a game, never vanish.** The SC2 Commander crashed when it lost its last base, and those lost
  games were silently missing from the score. Fixed (rally falls back to the start location; test added). Release: every
  match runner records crashed and unfinished games as errors in the result file and refuses to report a score while
  any game is missing.
- [ ] **An AI that fails to load must not score as a loss.** A BAR profile copied outside the game package compiled
  against older shared scripts, did nothing and "lost" in 8 s. Fixed (game's shared scripts installed with the profile;
  compile errors marked as errors). Release: a start check that every bot actually issued orders before a game counts.
- [ ] **Always run an unchanged copy as a control.** BAR round 1: the unchanged copy of "hard" won 8/10 against the
  original, so "beats 50 %" would have promoted noise. Release: every tuning round includes a control, and a candidate
  is compared with the control, not with 50 %.
- [ ] **Small samples mislead.** 10-game screens and 18-game self-improvement checks (SC2 P5: 16 vs 13) are within luck.
  Release: the factory reports a confidence range next to every win rate and asks for more games before promoting.
  Started 2026-12-24: `src/bot_mmorpg/plugins/ai_training/honest_score.py` gives every result file its 95 % range
  (Wilson), the chance an even pair scores that far from 50 %, an exact A-vs-B test (Fisher), and marks a score
  INCOMPLETE when games errored, timed out or are missing; BAR's `tune_round.sh` prints it after every round. 2026-12-26:
  the factory's `factory_job` verdict now shows `card_score_range95` next to the card score, and
  `devtools/learning_lab/compare_runs.py` compares two runs on paired seeds (sign test). Still to do: the SC2 improvement rounds.
- [ ] **Swap sides every time.** BAR's first start position won 14-15 of 20 on two maps; Dota's Dire won 3 of 3
  baseline games. Release: side swapping is the default in every match runner.
- [ ] **Base the bot on what the opponent really runs.** BAR's default AI loads the game package's "hard" profile, not
  the engine's "dev"; tuning from "dev" would have compared different bots. Release: the runner prints the exact
  profile/config each side loaded (the BAR log line "hard AngelScript Rules!" is copied into every profile and proves
  nothing).
- [ ] **Training models need a test on new maps or seeds before anyone calls them better.** Commander v0 copies its
  teacher 85-99 % of the time, but that is not playing strength. Release: a real-play final on held-out maps is part of
  every model card.

**Windows PC setup**

- [x] **`setup_pc.ps1` must give a working GPU and a working app in one run.** (Done: CUDA build with pinned numpy/pillow, backend extras, SC2 in its own venv, and a final `torch.cuda.is_available()` check.) It installed CPU-only PyTorch, skipped the
  CUDA step, clashed with burnysc2's numpy 2, and left out the sidecar's packages. Fixed by hand and in the script
  (CUDA build from the matching index, numpy/pillow pinned, SC2 in its own venv). Release: one tested setup run and a
  check that `torch.cuda.is_available()` is true at the end.
- [x] **`uv run` swaps the GPU PyTorch for the CPU one.** (Done: the worker guide says to lint with `uvx ruff@0.15.0`.) Lint with `uvx ruff@0.15.0` instead. Release: say so in the
  setup guide and protect `.venv`.
- [ ] **Games need the dedicated GPU.** SC2 crashed on the laptop's Intel chip until the owner set it to the NVIDIA GPU in
  Windows Graphics settings. Release: `pc_check` warns when a game's executable has no GPU preference.
- [ ] **Too many games at once freeze the PC.** 8 parallel SC2 games used 99 % CPU and 6 crashed. Release: the factory
  checks `system_health` before starting work and caps SC2 at 6 games.
- [ ] **Old replays need the old game build.** The saved SC2 replays (build 75689) cannot play on the current build.
  Release: record new games' replays on the build we have, and store the build number with every replay.
- [x] **Line endings change frozen hashes.** Windows checkouts turned LF into CRLF and broke frozen bot hashes. Done:
  `.gitattributes` keeps `*.py`, `*.lua`, `*.as`, BAR profile and pc_control JSON LF on every OS (test added).
- [ ] **Hugging Face over IPv6 hangs on this PC.** All uploads go through `devtools/windows_pc/hf_ipv4.py`. Release:
  build that into the upload helpers.
- [x] **`.gitignore` hides `*.json`.** (Done: exceptions for BAR profiles and pc_control incl. key maps; a test checks they are not ignored.) Profile and policy files were silently left out of commits. Release: explicit
  exceptions for every folder that keeps config JSON (BAR profiles, pc_control) and a test that they are tracked.
- [ ] **Disk space.** C: was nearly full; games go on E: (or H:), and downloads should be deleted after install.
  Release: `pc_check` reports free space per drive and where each game is installed.

**Driving games**

- [ ] **Dota 2 accepts only real mouse clicks**, so each local lobby needs full-screen control; spectators cannot be
  enabled in a local lobby, so a broadcast channel is used instead. Release: test `pc_click` (input on with
  `BOTMMO_PC_CONTROL=1`) and the OllaBridge vision loop on the lobby recipe so lobbies start by themselves.
- [ ] **The vision loop has never run with a real model.** No OllaBridge Cloud credential on the PC and no local model
  that reads images. Release: a tested vision model route.
- [x] **Spring (BAR) ignores its window position setting**; we move it with SetWindowPos. Only one BAR match at a time,
  because matches shared `infolog.txt`. Done 2026-12-24: `bar_match.py --slot <folder>` gives a run its own write
  folder (BAR's data still read through SPRING_DATADIR); `devtools/bar/tune_parallel.py` plays several profiles at
  once. Checked: two matches at the same time, both winners read from their own logs.
- [ ] **Dota games are slow** (30-60 real minutes, one at a time), so Dota is a low-priority side project (owner,
  2026-12-24). Release: try `host_timescale` in local lobbies and check the bots behave the same.

**Complete missions, not only watch (owner's aim, 2026-12-25; Veloren quest player, `docs/veloren-quest-task.md`)**

- [ ] **Aim for whole missions.** Most of our models only recognise something on the screen. The owner wants models that
  finish a mission or a quest from start to end. Release: every new game gets a mission with a pass rule the GAME
  itself decides (here: the quest giver pays the reward), before any training.
- [x] **Look for the game's own client library before clicking on screens.** Veloren's client is open source: a small
  program (`devtools/veloren/questbot`, GPL-3.0) plays without graphics, 45 characters at once on this PC, instead of
  one window at 0.4 pictures per second. It only connects to 127.0.0.1.
- [x] **"New seed" did not mean "new world".** The Veloren server loads its built-in map unless `map_file` says
  otherwise; the seed only changes details. `quest_env.py` now generates a real map per seed (about 4 minutes, then 5 s).
- [ ] The older `devtools/windows_pc/veloren_watch.py` still has this mistake: its "NEW world" is the built-in map. Use
  the same `map_file` setting there and correct the claim wherever that capture is described.
- [x] **Several servers on one PC need their own ports**, including the hidden web port (14005): the second and third
  worlds crashed without a message. Release: every server helper sets all ports and checks that they listen.
- [x] **Read how the game times things.** Villagers ignore an acknowledgement sent within 1.5 s; the first quest offers
  were lost because the bot answered too fast.
- [x] **Watch the teacher before learning from it.** The first teacher arrived in 57 % of its walks: its path finder was
  asked 5 times a second instead of 30 and got targets above or below the ground, so it was silent 86 % of the time.
  A network trained on that would have learned nonsense. Release: a teacher report (silent share, arrival rate, a few
  walks printed step by step) is required before a dataset is used.
- [x] **Late answers look like bad walking.** 30 characters in one Python process answered so late that the teacher was
  stuck 42 % of the time (5 % with 15 characters). Now one process per world and a delay meter in every recording
  (1-4 ms). With clean data the same network went from 18 % to 55 % of goals reached without help. Release: every
  real-time recorder and player reports its delay, and a run with a high delay is not used.
- [x] **Copying a teacher is not enough.** Trained only on the teacher's walks, the network reached 11 % of its goals: one
  mistake led to places it had never seen. Letting it walk and labelling its own mistakes (DAgger) is what works.
  Release: offer this in AutoTeach wherever a teacher can answer live.
- [x] **Never load the owner's PC fully.** It lost power twice under this work (2026-12-25 03:28 and about 18:10: up to 8
  worlds, 40 characters, a build and GPU training together). `devtools/windows_pc/gentle.py` now limits every heavy
  Veloren script: 2 worlds, 6 characters, 8 of 32 CPU threads at low priority, one heavy job at a time, GPU at about
  half load with a pause when warm. BAR (2 matches) and StarCraft II (3 games) use it too, only on the Windows PC.
  Release: use it in the remaining trainers, and
  let `system_health` say "full" long before 100 %.

**Our own testing (developer sessions, not the app)**

- Our tools send no input into online games that forbid bots; for those we only film the owner's own play
  (video + `.inputs.npz`). This is about how we test. The app itself has no game list and no game restriction.
