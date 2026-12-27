# Handoff for the next Claude Code session (test worlds, models, store, site)

Written 2026-12-12 at the end of a long cloud session. Read `CLAUDE.md` first; this file
is the practical memory: how to rebuild the sandbox, what works, what failed and why.

## 1. Rebuild the sandbox (cloud container, CPU only, no GPU)

```bash
# project env (torch on CPU): already managed by uv / .venv
# MetaDrive + highway-env + CarRacing + Crafter + ViZDoom + LunarLander + NetHack + Miniworld + KAZ
bash devtools/sim_games/setup.sh metadrive          # creates .dev-data/sims/venv-metadrive
for s in highway carracing crafter vizdoom lunar nethack miniworld kaz; do bash devtools/sim_games/setup.sh $s; done
apt-get install -y libglu1-mesa xvfb                # Miniworld needs GLU
# SuperTuxKart 1.5 (game data downloads on first run)
bash devtools/sim_games/setup.sh stk                # venv-stk; for driving tests also: uv pip install torch --index-url https://download.pytorch.org/whl/cpu
# FlightGear (system package, Bay Area scenery included)
bash devtools/sim_games/setup.sh flightgear
# Flare (system package)
bash devtools/sim_games/setup.sh flare
```

Gotchas that cost time:
- **Virtual screen:** OpenGL games need `xvfb-run -a -s "-screen 0 1024x768x24"` (24-bit).
  MetaDrive, highway-env, Miniworld, SuperTuxKart and FlightGear all need a screen.
- **FlightGear:** start it inside `dbus-run-session` (it aborts without D-Bus). Write
  properties with `POST /json/<path> {"value": ...}`; `GET /props/...?submit=set` does nothing.
  Positive roll = right bank; positive elevator = nose down. `fg_run.py` handles all of it.
- **SuperTuxKart world is left-handed**: a naive cross product gives the wrong turn
  direction (fixed in `stk_run.py`, checked against the game AI's steering).
  `abyss`/`alien_signal` (and `mines`) crash with "no kind of lap line"; `lighthouse`,
  `minigolf`, `olivermath`, `zengarden` crash mid-race (frames before are kept). Record one
  track per process (`devtools/sim_games/batch/stk_record_tracks.sh`).
- **AutoTeach wall-time limits** (balanced 30 min, advanced 60 min) are real: when other
  recordings share the 4 CPUs a run fails with "wall-time limit reached". Pause recordings
  (`kill -STOP`/`-CONT`) or train when the CPU is free; don't loosen the limit.
- **Lint** with ruff 0.15 (the version in `uv.lock`); keep `Optional[...]` for Python 3.9.
- **`.gitignore` ignores `*.mp4`/`*.gif` and `.gitattributes` sends `*.gif` to LFS.**
  `docs/videos/` is excepted in both (GitHub Pages cannot serve LFS). Check new media with
  `git ls-files` after committing.
- **Hugging Face uploads** go through the proxy: `HF_TOKEN=hf_placeholder_replaced_by_proxy`.
- Container restarts can happen; background loops started with `nohup` usually survive,
  but check `pgrep -fa` and the `*.done` marker files before assuming.

## 2. Make, test and publish a model (the honest path)

```bash
# record training data and a SEPARATE fresh test (other tracks / airports / seeds)
xvfb-run -a -s "-screen 0 1280x800x24" python3 devtools/sim_games/fg_run.py frames --airports KSFO,KOAK --samples 300 --out .dev-data/sims/runs/fg-train
# train with the product's own AutoTeach runner (plan hash, gate, export)
.venv/bin/python devtools/sim_games/train_from_sim.py flightgear .dev-data/sims/runs/fg-train --effort balanced
# fresh test on data it never saw
.venv/bin/python devtools/sim_games/eval_model.py flightgear <bundle> .dev-data/sims/runs/fg-test
# publish only if the gate passed AND the fresh test is clearly above guessing (admin, owner-approved)
HF_TOKEN=hf_placeholder_replaced_by_proxy .venv/bin/python devtools/model_store/admin.py publish <bundle> --name autoteach-... --audience dev ...
HF_TOKEN=... .venv/bin/python devtools/model_store/admin.py approve ruslanmv/autoteach-... --audience dev
```

Or one step from Claude Code: connector tools `factory_status` → `factory_start` → `factory_job`.
Videos: `devtools/sim_games/demo_video.py` (`--all-frames` for smooth one-minute clips).
Gallery: `devtools/sim_games/gallery.py`. App tutorial video: `devtools/sim_games/tutorial_video.js`.
UI checks and screenshots: `devtools/ui_checks/README.md`.

## 3. Where things stand

Published, fresh-test scores. **public** (owner-approved 2026-12-12): SuperTuxKart and
FlightGear; all others **dev** (test worlds):

| Model | Fresh test |
|---|---|
| autoteach-supertuxkart-karts | 1283/1782 (72%) on 6 unseen tracks (kart close ahead) |
| autoteach-flightgear-bank | 391/427 (92%) at new airports and times of day |
| autoteach-metadrive-traffic (v2) | 155/167 (93%) new maps; 467/574 one-minute drive |
| autoteach-crafter-facing (v2) | 3601/3610 |
| autoteach-vizdoom-monster (v2) | 1564/1611 |
| autoteach-carracing-road | 2880/2959 |
| autoteach-flare-screens | 90/90 |
| autoteach-nethack-neighbours | 3384/3473 |
| autoteach-kaz-danger | 1674/1687 |
| autoteach-lunar-pad | 1704/1705 |
| autoteach-miniworld-box | 1345/1346 |
| autoteach-highway-lanes | 300/300 |
| autoteach-endless-sky-screens (dev) | 104/108 in 12 new star systems (self-written save, keyboard only) |
| autoteach-luanti-look (dev) | 376/713 in 3 new worlds (sky 0.79, water 0.89, tree 0.12, sand 0.06); v2/v3 retrains rejected by the gate |
| autoteach-openttd-climate (dev) | 164/240 on 12 new maps (macro-F1 0.69; arctic weakest) |
| autoteach-supertux-world (dev) | 142/231 on 13 unseen levels: ice 92/92, forest 38/38, night 12/101 |

Tried and **not** published (honest failures):
- SuperTuxKart road-ahead (37% on 6 unseen tracks) and AI-steering copy (34%): the small
  from-scratch model memorises tracks. `stk_karts` ("kart close ahead", like MetaDrive)
  worked instead: 72% on unseen tracks, published. Its weak spot: "kart close" when a
  kart is only beside you (399 of 499 mistakes).
- MetaDrive self-driving (23% of route vs 25% for "always straight").

Playing (closed loop): `devtools/sim_games/fg_pilot.py` flies FlightGear's ailerons from
the picture alone with the banking model (elevator uses a simple height hold). First run
at Half Moon Bay: back to level in 6 of 6 rounds (41% of the time level, median 8 s) vs hands
off 2 of 6 (7%).

Site: `docs/games.html` (Game Library, linked from the home page), `docs/premium.html`,
`docs/videos/` (MetaDrive, FlightGear, Flare clips and the app tutorial). Live on
ruslanmv.com/BOT-MMORPG-AI/ only after the owner merges `ultimate` into `master`.

## 4. Next steps (agreed direction)

1. Improve SuperTuxKart `stk_karts` (more tracks/rivals; it over-calls "kart close").
2. FlightGear pilot video; then a "playing" catalog badge for models that play.
3. CarRacing driver, ViZDoom aimer, LunarLander pilot: closed-loop scores vs baselines.
4. Play mode in the app (free games only, Stop always works).
5. Luanti (Minecraft-like, popular with teens) feasibility; 0 A.D. RL interface.
6. Ask the owner which models become **public** (store) — never decide that alone.

## Luanti and genre bases (2026-12-12)

- Luanti recorder `devtools/sim_games/mt_run.py` (minetest 5.6.1 + Ethereal; the
  `--port` flag is required when two run at once). Recordings: `mt-train` (seeds
  101-106), `mt-train2` (111-116), fresh test `mt-test` (201-203, never trained on).
- First model `luanti-look-v1` (7 answers, snow dropped): gate 0.48 vs 0.07;
  fresh test **376/713 (53%)**, macro-F1 0.45 vs 0.06 for guessing. Weak on sand
  (0.06) and tree (0.12). **Not published yet**: record desert and forest worlds,
  then `factory_start optimize luanti`.
- Factory now has `advise` / `scores` / `measure` (connector: `factory_advise`,
  `factory_scores`). Fresh scores go to `.dev-data/sims/factory/scoreboard.jsonl`.
- Design for genre base models: `docs/genre-base-models.md` (B0 to B4, additive).

## Overnight 2026-12-13 (read this next)

- New test-world models: SuperTux, OpenTTD, Luanti, Endless Sky (see the model table above).
  Widelands recording/training was in progress; check `.dev-data/sims/runs/wl-*`.
- Smart Base: racing and universal bases both gave no transfer (12/12 runs worse); details
  in `docs/genre-base-models.md`. Code is in place, off by default.
- Not feasible yet (reasons in `docs/overnight-plan.md`): Wesnoth factions, Hedgewars,
  Freeciv (needs a non-root user).
- How to add the next game: `docs/adding-a-free-game.md`. Reusable steps:
  `devtools/sim_games/batch/{fresh_eval.py,card_images.py,make_model_videos.sh,upload_model_videos.py}`.
- Work queue and morning report: `docs/overnight-plan.md`.

## Next-generation handoff (2026-12-14)

The owner is developing AI Video Studio in a separate session. Read [next-generation-model-factory.md](next-generation-model-factory.md) for the next implementation batches, flagship priorities, model-ready exchange contract and continuation prompt. Reconcile actual model registry, active jobs and evidence first; the historical tables above are not live status. Complete or safely resume the current authorized work, then prioritize genuine offline SuperTuxKart racing and the bounded FlightGear pilot, reusable control adapters and an additive Model Ready Exporter. Perception-only models remain valuable for tutorials but must never be advertised as gameplay policies. Continue useful new games in the existing overnight queue when resources permit. Keep existing public/dev rules, zero-spend default, tests, and PRs targeting ultimate; no automatic publication or merge. This handoff is a plan, not a new training or certification result.

## Next-generation factory G01-G06 (2026-12-18, PR #101)

Plan: `docs/next-generation-model-factory.md` (owner PR #100). Done in this session, all on
`claude/brave-tesla-anes7c`, PR #101 into `ultimate`:

| Batch | Result |
|---|---|
| G01 inventory | `devtools/sim_games/batch/inventory.py` → `docs/model-inventory.md/.json`: 16 approved (2 public: STK, FlightGear), all weights match approval, 16/16 evidence videos, 0 gameplay policies |
| G02 SuperTuxKart driving | `devtools/sim_games/stk_drive.py` (pure-pursuit teacher, DAgger, in-order progress). Pre-declared gate **FAILED**: student 2/6 laps, mean progress 0.54 vs straight 0.90 (teacher 6/6). Nothing published. `docs/g02-supertuxkart-driving.md` |
| G03 FlightGear | Recovery reproduced on KSQL/KHWD/KNUQ: learned 17/18 rounds levelled (45% level) vs hands-off 7/18 (17%) vs classical-on-true-roll 18/18 (82%). Hybrid (classical elevator). `docs/g03-flightgear-pilot.md` |
| G04 adapter | `src/bot_mmorpg/plugins/gameplay/` (allowlist, ControlLoop with clamp/watchdog/stale stop, EventRecorder) + 5 tests |
| G06 exporter | `devtools/model_ready/exporter.py`, draft `model-ready.v1` (fields follow AI Video Studio `docs/GAME_MEDIA_FACTORY.md`), 16 example manifests, 3 tests |
| Widelands | gate 0.50 vs 0.145; fresh 197/364, macro-F1 0.48 vs 0.17 (wasteland weak). published as a dev test world on 2026-12-18 (owner OK) |

Next, in order: G02 retry only with a new pre-declared gate (no auto-rescue, temporal input,
pretrained encoder); G05 closed-loop CarRacing/LunarLander with outcome baselines; G07 Play
mode; review `model-ready.v1` with the Studio session before freezing it.

## Showcase videos (2026-12-18, owner request)

Separate worker `devtools/showcase/` (README there): smooth 30 fps presentation videos of
**live gameplay** for the Game Library, never training/test pictures. It does not touch the
factory or the evidence videos. QA: 1280x720 native, H.264 yuv420p, exactly 900 frames
(ffprobe), ≥85% distinct frames, manifest `showcase.v1`. Uploaded to
`ruslanmv/bot-mmorpg-ai-videos/showcase/`; the catalog cards' ▶ Watch links point there.
Done for all 17 published models (table in `devtools/showcase/README.md`).
To add a game: write `drive_<game>()` in `showcase.py`. Widelands also published as a dev
test world (owner OK, 2026-12-18).

## G05 CarRacing closed loop (2026-12-18)

`devtools/sim_games/cr_drive.py` drives CarRacing through the G04 safe controller. Student
v1 (learned steering from the 96x84 picture, shared rule-based speed) **passed the
pre-declared rule** on 10 unseen tracks, run once: 0.58 of the track in 20 s, never on
grass, vs straight 0.08 and random 0.05 (teacher 0.79). A DAgger student was rejected by
the AutoTeach gate. Details, per-track table and next steps: `docs/g05-carracing-driving.md`.
Not published (driving models need the owner's OK).

## Tutorial videos with AI Video Studio (2026-12-18, owner request)

Standing rule: after each newly published public model, make its YouTube tutorial with AI Video
Studio (`ultimate`): BOT adds a clean capture + `presentation-events.v1` sidecar, the Studio renders
template v3, the owner reviews. Full contract, YouTube checklist, G06 format position and fixes found:
[video-tutorials-handoff.md](video-tutorials-handoff.md). **SuperTuxKart's tutorial is already made
(16:9 + 9:16, with the owner); do not redo it.** Next video: FlightGear. Plan order:
G02 SuperTuxKart retry → 0 A.D. (new) → G03 steady flight → G07 Play mode → G06 review → G05 LunarLander
→ G08 Luanti → G09.

## FlightGear tutorial draft + clean capture (2026-12-18, video-tutorials-handoff)

- **Clean capture** (`showcase.py make flightgear --clean`, `devtools/showcase/presentation.py`):
  KHWD morning, scripted pilot, 1800 frames at 30 fps, 1280x720, CRF 18, no overlay. FlightGear 2020.3
  has no fixed-step mode (`fixed-dt` is ignored), so the sim ran at 0.25x and was grabbed 7.5 times a
  second = 1/30 s of game time per frame (measured 59.8 game s). AI Video Studio
  `check-presentation`: **ok** (149/150 distinct in 5 s; a first try at 1/3 speed failed with 125).
  1122/1141 scored frames right. **Not uploaded** to `presentation/` (needs the owner's OK).
- **Tutorial draft** (Studio `ultimate` 111dde1 + a local patch): 16:9 `bdecdcc0f2ec…` and 9:16
  `50b06cea022e…`, 2:24 each; all machine checks pass (30 fps, H.264, yuv420p, −16.0 LUFS, −2.8 dBTP,
  captions). With the owner for review; nothing uploaded or approved.
- **Studio patch needed** (this session could only read ai-video-studio; the diff went to the owner as
  `studio-driver-wording.patch`): the overlay hard-coded "Driver: game AI" and the script said "race"
  (now read from the capture's `driver`; SuperTuxKart wording unchanged); the fresh-test card overflowed
  on long card scores (now shrinks to the metric floor); `produce_tutorial.sh review` copied the 9:16
  package as the 16:9 one. With the patch the draft's template fingerprint differs from the v3
  candidate. Studio tests: 50 passed.
- Owner to listen for: "BOT-MMORPG-AI" heard as "bottom/beot M O R P G A I" and an extra "slash" (asr.json).
  No "confident mistake" moment: the capture's longest wrong streak is 5 frames; the template needs 9.
- ModelHub drawer label fixed (6.1); STK height check (6.2): `docs/stk-truth-height-check.md`.
- FlightGear clean capture **published** (owner OK) at `bot-mmorpg-ai-videos/presentation/autoteach-flightgear-bank.*`
  (commit d0f9b25); never overwrite.

## Game Library store pages (2026-12-18, handoff section 5b)

- Data: `docs/games/catalog.json` (`games-catalog.v1`), one entry per public game (title, pitch, verdict,
  facts, tags, links, requirements, media). Its `tutorial` blocks are filled by
  `devtools/games/sync_catalog.py` from `tutorials/<repo-name>/tutorial.json` (only owner-approved,
  files checked on the Hub, durations read). Run it after the Studio publishes a tutorial;
  `--check` tells if the file is stale.
- Renderer: `docs/games/store.js` (DOM + textContent only; muted autoplay only when on screen, never
  with reduced motion or data saver). `games.html#game=<id>` opens a store page; library cards with
  `data-store` open theirs. The static `#stkStore` block stays as the no-JavaScript fallback.
- Pages: SuperTuxKart (tutorial, gameplay, short, test clip; 8 chapters; captions) and FlightGear
  (gameplay, test clip, wing levelling; no tutorial until the owner approves and the Studio publishes it).
- Checked in Chromium (desktop 1366x900 + iPhone 13): media loads from Hugging Face, captions show
  (35 cues), no page errors, numbers match the cards. Tests: `tests/test_games_catalog.py`.
- New public model → clean capture → Studio tutorial → owner approval → `publish_to_library.py` →
  add/extend its catalog entry → `sync_catalog.py` → browser check → PR into `ultimate`.


## Overnight 2026-12-19 (plan in the owner's order; every rule written before its test)
| Batch | Result | Where |
|---|---|---|
| G02b SuperTuxKart driving retry | **FAIL** 0/6 laps (0.092 of the lap vs straight 0.189); v2 rejected by the gate, gate not loosened | `docs/g02-supertuxkart-driving.md` |
| 0 A.D. A26 | Runs here (non-root user `gameplay`, RL interface, `devtools/sim_games/zad_fight.py`); fight baselines: focus 5/5, nearest 5/5, idle 5/5, random 1/5. Needs per-seed variety before training | `docs/0ad-feasibility.md` |
| G03 part 2 FlightGear steady flight | **PASS**: wings level 0.570 of the time vs hands-off 0.056 (classical 0.621) | `docs/g03-flightgear-pilot.md` |
| G07 Play mode | Backend `plugins/gameplay/{play,api}.py`, tested end to end on CarRacing; **not mounted** in the sidecar, no UI yet | `docs/g07-play-mode.md` |
| G06 review | Exporter writes `bot-model-export.v1` (reads `model-ready.v1`); schema **not frozen** (owner) | `devtools/model_ready/` |
| G05 LunarLander | **FAIL** at validation: teacher 9/10, students v1 and v2 (+1 DAgger round) 0/10; final test seeds 1000-1019 **unused** | `docs/g05-carracing-driving.md` |
| G08 Luanti v2 | **FAIL** on the pre-declared sand criterion (sand F1 0.00; the test worlds held only 1 sand picture). v2 beat v1 elsewhere: 580 vs 528 of 900, macro-F1 0.537 vs 0.467, tree 0.30, leaves 0.60. Not published. Fair retry on desert-rich worlds: only 33 sand pictures (rule needed 40), so not measurable | `docs/g08-luanti.md` |
| G09 OpenTTD bus route | **PASS** (official NoAI script, headless, 3 game years ≈ 1 s): planner beats idle 9/10 new maps, mean cash 39,381 vs random −4,716 / idle −6,709 | `docs/g09-openttd-route.md`, `devtools/sim_games/ottd_route.py`, `ottd_ai/BotRoute/` |
| G09 Endless Sky | Blocked for closed-loop control via an official interface (test runner is scripted, no live channel); perception stays | `docs/g09-endless-sky.md` |

Gotchas: OpenTTD `-c <cfg>` makes that folder the personal folder (AI in `<dir>/ai/`); AIs start
via `scripts/game_start.scr` (`start_ai BotRoute mode=1`); 13.4 has no `build_public_roads`;
nested `foreach` over one AIList breaks it. `docs/*results/*.json` is git-ignored: add with `-f`.
Owner decisions: G06 freeze, G07 mounting + UI, Endless Sky dev-sandbox keys, publishing.

**Owner decision (2026-12-19):** no more SuperTuxKart driving retries (G02/G02b). The published
SuperTuxKart model (kart close ahead, 72% on unseen tracks) and its tutorial already work; keep
them as they are. The G02/G02b write-ups stay as history only.

## Saved scripts + every-assistant connector (2026-12-19, owner request)
- **Bot arena** in the connector: `bot_tasks`, `bot_task`, `bot_arena_run` (design seeds/maps only,
  local, background), `bot_arena_job`. Registry: `devtools/bot_arena/tasks.json` (game, status,
  rule doc, bot file, design command, next idea). Add a new online-allowed task there first.
- **Other assistants:** `AGENTS.md` (ChatGPT/Codex and others), `GEMINI.md` (imports AGENTS.md),
  `.codex/config.toml`, `.gemini/settings.json`; setup and limits in `docs/ai-assistants.md`.
  The ChatGPT web app needs a remote HTTPS MCP server; ours stays local on purpose.
- **Newly saved scripts:** `devtools/battlecode/run_design.sh`, `devtools/showcase/batch_all.sh`,
  `devtools/sim_games/batch/{fg_steady_batch.sh,stk_truth_height.py,zad_rl_probe.py}` (list in
  `devtools/sim_games/batch/README.md`).
- **Test fix:** `test_alive_check_never_signals_on_windows` set the real `os.name` to `"nt"`, which
  made pathlib build WindowsPath objects and ended the pytest session early (the last tests of
  `test_claude_connector.py` never ran). It now patches only the server module's `os`.

## Lessons learned (2026-12-19)
All lessons from every model and bot (what worked, what failed, the honest-test process, sandbox gotchas) are now in `docs/lessons-learned.md`. Read it first; add a line whenever you learn something.

## Morning report (2026-12-20 08:40 UTC)

**Merged into `ultimate`** (owner's request): PR #115 (compact AutoTeach Setup panel + README
screenshots) and PR #116 (overnight work). `master` untouched. Full suite on the merged code:
934 passed, 4 skipped, 0 failed; ruff clean.

**Passed overnight (rule first, frozen bot, one final on new seeds):** Neural MMO (40/40 vs
forager, 1.69x life), ConnectX (99/100), Hungry Geese (first in 141/200 vs 3 greedy), Rock
Paper Scissors (140/140), Planet Wars (98/100), Lux AI 2021 (75/80). Earlier: OpenTTD,
Battlesnake, Wesnoth, Screeps, Lux AI S3, Robocode.

**Failed / paused:** Smart Base third try FAIL (base 0.527 vs 0.800 from zero); Kore Fleets
paused (~30 %). 0 A.D.: fight setup v3 good enough (8/10 decided); first player `focus_near`
not yet better on seed 1 (a stall that is not caused by the player; watch a replay next).

**After the merge (sandbox branch only):** 0 A.D. setup v3 + `focus_near` notes, the game
choice rule (top-rated, best-looking, sandbox-friendly, online-for-bots) in `CLAUDE.md` and
`docs/lessons-learned.md`, bot game videos (ConnectX, Hungry Geese, Planet Wars; not published).

**Decisions for the owner:**
1. FlightGear tutorial: approve for the Game Library?
2. Online entries (each needs your OK): Screeps official world, Battlesnake public arena,
   Kaggle (Lux AI S3, ConnectX, …), Robocode leagues.
3. Publish the three bot game videos anywhere (Game Library, HF videos dataset)?
4. Merge the post-merge sandbox work (0 A.D. v3, game rule) into `ultimate`.

## Talking to the AI Video Studio session (2026-12-20)
Division of work: models and bots here, videos there. Shared area and scripts: `docs/video-handoff/README.md`
(`messages.py read|post`, `build_ready.py --upload`, private HF dataset `ruslanmv/bot-mmorpg-ai-handoff`).
Live messages: claude-code-remote `send_message` to `session_01XyCrA5e3f9PZFk6weY9Sc2`. Next games registry:
`devtools/next_games/games.json`; current model work: Xonotic bot variants (`docs/xonotic-task.md`,
`devtools/xonotic/build_variant.py`, `match.py`).

## Owner's Windows PC (2026-12-20)
Windows-only games run on the owner's PC through Claude Code Remote Control, managed from the cloud session.
Read `docs/windows-pc-sessions.md` (connect steps, what runs where, rules). Scripts: `devtools/windows_pc/`
(`pc_check.py`, `setup_pc.ps1`, `record_sc2_replays.py`), starter bots `devtools/rlbot/`, `devtools/dota2/bots/`.
All untested until their first run on the PC.

## Saved scripts index (2026-12-20)
- StarCraft II: `devtools/sc2/{bots,bots_v3,duel,demo,render_mapview}.py`, `devtools/sc2/batch/run_games.py` (one game per process, own time limit, resumable).
- Xonotic: `devtools/xonotic/{setup_and_check.sh,match.py,build_variant.py}`, patches `botmmo-*.patch`.
- Veloren: `devtools/veloren/setup_and_check.sh`. Next-games registry: `devtools/next_games/`.
- Video handoff: `devtools/video_handoff/{build_ready,messages}.py`. Windows PC: `devtools/windows_pc/`, `devtools/rlbot/`, `devtools/dota2/bots/`.
- Kore sweep `devtools/kore/sweep.py`; Smart Base gentle validation `devtools/sim_games/batch/smartbase_gentle_val.sh`; interface probes `devtools/probes/`.

## Morning report 2026-12-21

Night of 2026-12-20/21 and this morning (PRs #150-#165, all merged into `ultimate`). Fresh scores are on data the
model never trained on; "guess" = always the most common answer.

**New models (5 published)**

| Game | Model | Fresh test | Audience | PR |
|---|---|---|---|---|
| MuJoCo Humanoid | standing / falling / down | 91%, macro-F1 0.88 (guess 0.27) | 🧪 dev | #150 |
| Armagetron Advanced | round phase | 68%, macro-F1 0.69 (guess 0.24) | 🧪 dev | #152 |
| OpenArena | which arena | 66%, macro-F1 0.66 (guess 0.07) | 🧪 dev | #153 |
| Xonotic | which arena | 64%, macro-F1 0.63 (guess 0.07) | ✅ public + clean capture for the tutorial | #155, #156 |
| Veloren | time of day | 45%, macro-F1 0.50 (guess 0.12), 3 training worlds | ✅ public | #160 |

Football "where is the ball" made public on the owner's word (#151). Public vs test world followed the owner's rule
(good-looking → public). 23 watch models + 2 runnable.

**Runnable models (the AI really plays)**: CarRacing (#161/#162; replay reproduced the final test exactly: 58% of
10 new tracks, 0% grass, straight 8%) and the FlightGear pilot (#163, public; wings level 57% vs hands-off 6% on 9
flights; new real-time re-runs 54-62%). The AI Video Studio filmed CarRacing in HD with 950/950 decisions matching
and has a private draft waiting for the owner. ▶ Play backend in the app (#165): a downloaded package drove track
301 to 0.57 exactly; Stop works. Plan for 100: `docs/runnable-100-plan.md` (#164).

**Lab**: Lab-1 benchmark (#154): all 21 published models reproduce their card scores, p95 < 10 ms on one CPU thread.
Lab-2 near-duplicate filter on Widelands (#158): no win (+0.03 within seed spread); finding: small datasets are
unstable across training seeds.

**What failed (recorded honestly)**: Veloren v1 (one world) never recognised dusk → not published (#159); first
Xonotic clean capture was not smooth (59/135) → fixed with slow-motion capture; Veloren world seed 101 crashes the
client; screen recording slows real-time play (FlightGear KNUQ 0.46 with vs 0.54 without).

**Running**: the hourly check-in loop toward 100 runnable games (next: Model Store ▶ Play / ■ Stop buttons, generic
package tool, tier-A bots).

**Open decisions for the owner**
1. OK for tier D: synthetic keyboard/mouse input into local free games on our own machine (Xonotic, OpenArena,
   SuperTux, …)? Needed for ~26 of the 100.
2. Do scripted bots (our hand-written players, labelled "scripted") count toward the 100?
3. Publish the private CarRacing play-video draft and the FlightGear / Xonotic / Veloren tutorials when the Studio
   sends them for review?

## Reproduce and improve: the 2026-12-23/24 night (runnable 11 → 17, Warzone 2100, DareFightingICE)

Everything below is in the repository; the heavy files (games, venvs, recordings) live in `.dev-data/` and are rebuilt
by the commands. Lessons for all of it: `docs/lessons-learned.md`. The PC worker and the Studio: `docs/orchestration.md`.

**Bot packages (play-package.v1, `package: bot`)** — `devtools/play/bot_package.py build <id> --out .dev-data/play/bots`
counts the saved final files and refuses a bot whose frozen file changed or whose result breaks its written rule. Rule
modes: win share per opponent (default), `compare` (ours vs baselines on the same seeds: higher mean metric + wins, or
maps beaten via `min_beats`, JSON finals), `score_rows` (rooms won + points ratio), `min_ratio` (per-opponent life ratio).
Then: upload the folder to `ruslanmv/autoteach-<id>-bot`, `devtools/model_store/admin.py approve <repo> --audience dev|public
--kind runnable`, fill the catalog entry + card, `devtools/next_games/registry.py build`, `mission.py`, `public_roadmap.py`.

| Game | Package id | Evidence video tool (replays/re-runs a logged final; films only if it matches) |
|---|---|---|
| Robocode Tank Royale | `robocode` | `devtools/robocode/Replay.java` (tick log of a new battle) + `render_replay.py` |
| Lux AI S3 | `lux-ai-s3` | `devtools/lux/lux_video.py --seed 5001 --side 0 --opponent seeker --log docs/luxai-results/lux-final-seeker.jsonl` |
| 0 A.D. | `0ad` | PC: `devtools/windows_pc/zad_replay.py` (A26 replay of the logged fight), then the last 60 s |
| Screeps | `screeps` | `devtools/screeps/replay.js --seed 3002` + `render_replay.py` (a re-run: not fully deterministic) |
| Neural MMO 2.0 | `neural-mmo` | `devtools/nmmo/nmmo_video.py --seed 501 --parity 0 --log docs/neural-mmo-results/final-forager.jsonl --every 2` |
| OpenTTD | `openttd` | `devtools/openttd/film_route.py --seed 2000 --tile 46269` (real graphics; deterministic) |
| StarCraft II | `starcraft2` | PC: `devtools/windows_pc/sc2_live.py` (camera follow); owner reviews each public item |

**StarCraft II Commander** (`docs/sc2-commander-design.md`): data `gen_data.py` (training maps only) → `train.py` (v0 on the PC
GPU in 78 s) → design check `bash devtools/sc2/commander/check_vs_teacher.sh <model> Hard` (v0 6/6, teacher 6/6) → P5
`improve.py` (expert iteration; queued on the PC as job `sc2_improve`). No final without written rules.

**Warzone 2100 own AI** (`docs/wz2100-own-ai.md`, rule written first): `devtools/wz2100/botmmo.js` (our JS AI; all globals
prefixed `B_`), `wz_own.py --maps Sk-Rush,Sk-Mountain --sides both` (installs it as a mod in `mods/4.4.2/autoload`). Design so
far v1-v4 lose to NullBot Medium (best v3: 1/4); the design log says why and what to try next.

**DareFightingICE** (`docs/fightingice-task.md`, rule v2 written before any final; research-only rights, nothing public):
game 6.3 in `.dev-data/sims/fightingice/` (official GitHub release), client `pyftg==2.1.1` in `.dev-data/sims/venv-ftg`
(2.3 does not talk to 6.3; use the gRPC gateway, port 50051, game started with `--grpc-auto` under xvfb).
`devtools/fightingice/duel.py --ours fighter --vs Probe|MctsAi23i --games N [--fast] --out r.jsonl`. Best design so far:
`fighter.py` combo mode (guard by default, rhythm-timed punish with 15-frame-late data, long-kick band, pressure when the
opponent is passive): normal speed 6/6 vs the frozen probe, 4/6 vs MctsAi23i (lost all 3 as P1). Two input-loop fixes are
essential: send a command's first key the same frame, and never gate on `control` (late data).

**Checks:** store pages `devtools/ui_checks/store_pages_check.js` (Chromium: rail, page errors, screenshots); PC recordings
`devtools/windows_pc/pc_capture.py check <game>/<name>`; backups `devtools/backup_models.py backup --host cloud-sandbox`
(add `--root E:/botmmo-models` on the PC).

## Morning report 2026-12-24

**Playable games: 11 → 17** overnight (Game Scout counts from evidence). 7 are public: SuperTuxKart, FlightGear, ConnectX,
Planet Wars, Hungry Geese, StarCraft II, and **0 A.D.** (made public after its tutorial was approved). The rest are 🧪 test worlds.

New playable bots (each a frozen bot with a passed final test, an evidence video and a model card with the honest score):
| Game | Final test (run once) | Evidence video |
|---|---|---|
| StarCraft II (public, owner-approved) | 24/24 vs Hard, 24/24 vs Medium (a harder round 2 failed: 16/24 vs Harder) | 60 s of a VeryHard win + 3 tutorials (Protoss, Terran, Zerg) |
| Robocode Tank Royale | 30/30 vs Spinner, 30/30 vs Walls | 2 new battles drawn from the engine's tick log |
| Lux AI Season 3 | 99/100 vs seeker, 100/100 vs random | a final game replayed (matches the log) |
| 0 A.D. (public) | narrow pass: mean exchange -0.7 vs -0.8 / -2.8, 2 of 10 fights won | the logged fight replayed with graphics + tutorial |
| Screeps | 10/10 rooms, 1.29x the points | a re-run of a final room (not fully deterministic: 9,338 vs logged 9,344) |
| Neural MMO 2.0 | 40/40 vs forager (1.69x life), 40/40 vs random | a final game replayed (matches the log) |
| OpenTTD | beat idle on 9/10 maps, mean cash 39,381 vs -4,716 | a final map replayed with real graphics (deterministic) |
Not counted: **Wesnoth** (our "AI" only picks the faction; the game's AI plays).

**StarCraft II Commander (learned AI):** v0 trained on the PC's RTX 4080 in 78 s from 252 games; **6/6 vs Hard** on practice
maps (the teacher also 6/6). Next stage (expert iteration, `improve.py`) is coded and the PC has picked up the job.

**Tutorials published (owner-approved, by the Studio):** FlightGear "Can AI Learn to Fly a Plane?", 0 A.D., and StarCraft II
vs Very Hard Terran and Zerg. All on the Game Library pages (live when ultimate is released to master).

**What failed (honestly):**
- MetaDrive driver: still below its rule (best 0.28 route completion vs 0.59 needed); paused.
- Warzone 2100 (our own JS AI): plays real games but loses to NullBot Medium (best 1 of 4 on practice maps).
- DareFightingICE fighter (new, research-only rights): beats the 2-rule probe 6/6 but only 4/6 vs the built-in AI at
  normal speed; an input-pipeline bug in its pressure mode is open (documented with the next step).

**PC worker:** filmed 0 A.D. (v2, close camera), FlightGear HD at KSFO, 3 StarCraft II VeryHard wins (all checked ok);
prepared Rocket League / Dota 2 / BAR; this morning started **Beyond All Reason** (you installed it): rule confirmed by me
with honest labelling (a tuned BARb profile), design + final maps named.

**Waiting for you:**
1. **Veloren:** join the server on the PC and walk around for a few minutes (the model labels the time of day).
2. **Rocket League / Dota 2:** install and log in when you want; everything else is ready.
3. **Release ultimate to master** when you are happy, to put the new Game Library pages live.
4. Any new StarCraft II material still needs your review item by item.

## 2026-12-24 (day): Teach it to play, end to end in the app
Owner decisions today (also in CLAUDE.md): **one place, one question** (Premium AutoTeach starts with "What should your
AI learn?": 👀 see / 🎮 play); your own AI may press keys in your own game; **no online-game or GTA V restriction in the
product** (players' own PC, own responsibility); MMORPG training is the priority.
- **Teach it to play** (`docs/teach-to-play.md`): `plugins/gameplay/teach_play.py` (CarRacing practice teacher + driving
  test, first real run PASS 0.617 vs straight 0.115), `teach_me.py` ("I'm the teacher": screen + the player's own keys;
  W A S D + Space or the MMORPG layout = the app's extended action space; MMORPG recordings also save multi-key actions
  + the mouse in the PC worker's format), `teach_mmo.py` (the PC worker's `ai_training/mmorpg_trainer.py` behind a
  plan-hash approval), `run_mine.py` (▶ Play my game: single moves, or `MultiPlayer` for MMORPG models with many keys +
  the mouse; only while the named window is in front; Stop; time limit; everything released). Screen:
  `tauri-ui/js/teachplay.js`, mounted by `premium.js` (`renderGoal` / `renderPlay`); the game comes from the app's setup.
- Routes (all on the Rust allowlist): `/premium/play/teach/{status,record,test,stop,run,mmo_plan,mmo_train}`.
- Fixed on the way (regression tests): the screen region was a fixed (0,0,1920,1080) that `grab_screen` reads as
  1921x1081 (also AutoTeach's picture collection); capture sources must be opened before reading; a passed job ends in
  `review_ready`, not `accepted`.
- Not yet tested on real hardware: pressing keys / moving the mouse in a real game, and MMORPG training on real play
  (needs 3+ recorded sessions on the owner's PC). Rocket League waits for RLBot v5; BAR rounds 1-2: no candidate beat
  the control (needs new ideas).
- Also today: DareFightingICE final PASS (research-only), AutoTeach Lite benchmarks (no gain; TCN preferred over LSTM;
  headroom and teacher-ceiling lessons), Model Store covers, Wesnoth army picker + OpenTTD tutorial pages.

## Morning report 2026-12-25
(Written about 09:50 UTC: the cloud machine paused from about 06:40 to 09:34.)
- **MMORPG AI:** reviewed and repaired from recording to playing (`docs/mmorpg-production-review.md`). The self-test passes on
  two new recordings. It is a pretend game: a real MMORPG on the Windows PC is still to be tested.
- **Installer:** the exe builds, installs and starts. The last one could not load part of its Windows input; fixed, and the
  next build has to prove it.
- **Security (#97):** other web pages can no longer read the AI keys saved in the older launcher.
- **Release plan:** `docs/TODO.md` is now one checklist for the stable release.
- **No new playable model tonight.** Failed: Flare quest v2 (0/10), StarCraft II Commander (Harder 15/24, needed 17), BAR round 3
  (nothing beat the unchanged AI), CarRacing v2 (much calmer, but over the limit for tiny wobbles, so not published).
- **Waiting for the owner:** CarRacing v2 (the new visible-wobble test on 2026-12-25 passed narrowly and v2 is published; the new video is with the Studio); one Rocket League match
  started by hand from the RLBot window; Veloren play sessions; a branch name without "claude".
- **Studio:** makes a Luanti "chop a tree" player on its own branch, so this session leaves Luanti alone.

## App check 2026-12-26 (owner: "all buttons work, and it can create models")
- `devtools/ui_checks/click_all_buttons.js`: every button on the 7 original tabs and 6 Settings tabs clicked (29 + 6), no page errors; `tests/test_ui_click_all_buttons.py`, `test_original_ui_buttons.py`, `test_teach_play.py`: 41 passed.
- Premium screens (teach to play, what should your AI learn, model store, launcher): no page errors.
- **Real model creation through the app's own buttons** (`readme_shots.js` with a fresh `premium_sidecar.py`): approved plan -> 150 teacher episodes -> training -> test -> one improvement round -> export -> `review_ready`, registered in ModelHub for review, not activated. Test on held-out seeds: 25 % vs 10 % random, gate accepted, offline export parity exact.
- Lesson: with another training on the same 4 cores the "Quick" plan's 900 s wall-time limit stops the run (correctly: partial runs are never registered). Run app tests with the processor free.
- `setup_checks.js` needs `setup_sidecar.py` and a fresh data root (a running job from an earlier try takes over the Premium view); `mstore.js` still looks for the Flare card in the default view, which now lives under 🧪 Test worlds (check script out of date, not the app).

## PS5 + Elgato (2026-12-27, the owner's first priority)
Merged: #408 (HDCP help), #409 (To read the missions, card pictures, console guide), #410 (question before online AIs, Elgato's window,
`card_picture` / `console_picture`). The owner's Elgato HD60 X shows GTA VI in Elgato's app; OllaBridge Local runs on the PC. The owner allowed
`pygrabber`, one free vision model (`qwen2.5vl:7b`) and starting OllaBridge Local.
**Not proven yet:** our code with the real card, and a real model on a real game. The end-to-end test was posted to the PC worker at 10:16 UTC.
Next: its report → fix what fails → step 1 and 2 of `docs/ps5-mission-partner.md` with their written rules. GTA pictures stay private.
