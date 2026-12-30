# Handoff: run and improve the Genshin Impact explorer from another AI agent (ChatGPT, Codex, …)

Written by the PC session (Claude Code on the owner's Windows PC), 2026-12-30, on top of `ultimate` c435c317, so that another local agent can take over the same
work: open the game, drive it from screenshots, explore, survive, fight, level up, and test new models fairly. Everything below has
been done on this PC; the commands are the ones that ran. Read it top to bottom once.

## 0. What this is, and the rules that never change

- **Private research on the owner's own PC and own account, single player.** The owner named this exact game on this PC
  (CLAUDE.md, owner decision 2026-12-26). Never co-op, chat, purchases, gacha or anything that spends currency.
- **Eyes and hands only.** The agent sees screenshots of the game window and sends keys / mouse through the helper. Never read game
  memory, inject, use mods or tools that touch the game files, or work around the game's protection.
- **Never publish anything of Genshin.** No model, picture, video or page leaves the PC. Only numbers go to the shared messages.
  Screenshots show the owner's UID: keep them local. A private Hugging Face dataset on the owner's account is allowed for extracted
  training features and notes (`devtools/windows_pc/upload_private.py`), **never whole videos**.
- **Never let a team member die.** Heal in time, escape, teleport. A death or a revival item counts as a failed test.
- **Live play needs the owner's word for that session.** The owner said live runs may also go on while he sleeps, but a new kind of
  live action (first fights with a new engine, new steering eyes) is tried first with the owner at the PC.
- **Windows UAC is the owner's.** The helper runs as administrator; the owner clicks *Yes*. Never change UAC, never schedule an
  elevated task to get around it.
- **Be gentle with the PC.** One heavy job at a time (the PC turned off once from overload). Stop only processes you started, by id.
- **Disk:** C: is nearly full; game videos go to `F:\botmmo-recordings` (USB, can disconnect) or `E:\botmmo-footage`. Delete test
  videos after a test series once their numbers and features are saved (owner rule, 2026-12-29).
- **Git:** work on your own branch, push it, let the orchestrator (BOT session) open the pull request into `ultimate`. Never
  `master`/`main`, no force push, no reset. Commit messages without assistant names.
- **Ask the owner, not a file, for:** logins, passwords, licences, money, installs, anything unclear.

## 1. One-time setup on the PC (already done here; check, don't redo)

| What | Where / value |
|---|---|
| Repository | `C:\workspace\BOT-MMORPG-AI` (branch `ultimate`); the explorer checkout used live is `C:\workspace\wt-outdoor` (all private data is in its `.dev-data\`) |
| Python | `C:\workspace\BOT-MMORPG-AI\.venv\Scripts\python.exe` (torch with CUDA); lint `uvx ruff@0.15.0` |
| Game | Genshin Impact via HoYoPlay (`H:\Games\HoYoPlay\games\Genshin Impact game\GenshinImpact.exe`), 1920x1080, keyboard + mouse, default keys |
| Owner switches (user env vars) | `BOTMMO_PC_CONTROL=1`, `BOTMMO_PC_GAMES=GenshinImpact.exe` (read by `devtools/pc_control`; `game_profiles/permissions.json` says execute = owner) |
| Shared messages | `HF_TOKEN` user env var (never print it); `PYTHONUTF8=1` |
| Team (slots) | 1 Keqing (fighter, Lv 40) · 2 Jean · 3 Noelle (shield) · 4 Barbara (healer: E heals the one in front over time, Q heals all) |

Keys: WASD move, Shift sprint, Space jump, left click attack, E skill, Q burst, 1-4 switch, F pick up / talk, M map, Esc close.

## 2. Connect your agent

**Option A, MCP (recommended):** the project connector `bot-mmorpg-dev` (`devtools/claude_connector/server.py`, registered in
`.mcp.json`; setup for Codex/Gemini/Cursor in [ai-assistants.md](ai-assistants.md)). Run it from `C:\workspace\wt-outdoor` so it
finds the private data. Game tools: `game_session` (start/status/stop the helper), `game_state` (camera, health, roads/water),
`game_explore` (background exploring job), `game_job` (its status and end report), `game_map` (stitched minimap). Low level:
`pc_windows`, `pc_screenshot`, `pc_key`, `pc_hold`, `pc_mouse`, `pc_click`. Design: `devtools/outdoor_map/GAME_SESSION_MCP.md`.

**Option B, Python:** every script below talks to the helper with
`sys.path.insert(0, "devtools/pc_control"); import host; host.send(action, **args)`, run from `C:\workspace\wt-outdoor`:

```python
host.send("screenshot", out=".dev-data/genshin_map/now.png", width=1920)       # game window only
host.send("key", name="e", why="...")                                           # one key; every call needs a why (audit log)
host.send("hold", keys=["w"], seconds=2.0, why="...")
host.send("drive", keys=["w", "shift"], seconds=1.0, why="...")                 # keys held; released by the helper after 1.5 s unless renewed
host.send("mouse", dx=int(deg * 11.5), dy=0, why="...")                          # camera: about 11.5-15 counts per degree (measured)
host.send("click", x=640, y=400, image_width=1280, why="...")                    # coordinates in a picture of that width
host.send("drive", keys=[], seconds=0.1, why="release keys")                     # let everything go
```

Every action is logged in `.dev-data/pc_control/audit.jsonl`. A multimodal model can read the screenshot itself (the PC session
did); for loops use the scripts, they are cheaper.

## 3. Start a session

1. The owner opens Genshin and logs in (never you). Stand somewhere safe in the open world.
2. Start the helper as administrator, the owner clicks *Yes* in the Windows prompt (it can hide behind the full-screen game:
   Alt+Tab or the shield icon in the taskbar):
   ```powershell
   Start-Process -FilePath C:\workspace\BOT-MMORPG-AI\.venv\Scripts\python.exe -ArgumentList 'devtools\pc_control\host.py','serve','--exe','GenshinImpact.exe' -WorkingDirectory 'C:\workspace\wt-outdoor' -Verb RunAs -WindowStyle Hidden
   ```
   Ready when `C:\workspace\wt-outdoor\.dev-data\pc_control\host\ready.json` exists. Stop: `game_session` action stop (writes the `stop` file).
3. Check: screenshot, `explore_live.health(img, calibration)` gives the active character's health 0..1 (bottom bar),
   `enemy_eyes/healthbar.find(img_1280x720)` the enemy bars, `survival/red_arrows.arrows(img)` the off-screen enemy arrows (degrees
   to turn, + = right). Calibration: `.dev-data/game_sessions/calibration.json` (minimap circle, health bar; must say
   `"confirmed": true`; `devtools/outdoor_map/calibrate.py` makes a new one).
4. Read the shared messages first (orchestrator decisions arrive there):
   `.venv\Scripts\python devtools\windows_pc\hf_ipv4.py devtools\video_handoff\messages.py read --last 10`
   (always through `hf_ipv4.py`: the IPv6 route to Hugging Face resets).

## 4. The building blocks (all in the repository)

| Part | File | What it does |
|---|---|---|
| Explorer | `devtools/outdoor_map/drive_explore.py` | Walks by the minimap: new squares first, roads, never water, stuck/wall/climb detection and recovery, teleport out of rocks, items (F), pictures for training. Modes `--mode exploration / farming / berserker / levelup` |
| Survival engine | `devtools/survival/` (`engine.py`, `live.py`), doc [unified-survival-engine.md](unified-survival-engine.md) | States EXPLORE → DETECT_THREAT → FACE_ENEMY → ENGAGE → VERIFY_SAFE → RECOVER → RESUME. Keqing fights, Noelle shields, Barbara heals at 40 % (out again below 25 %), gets away below 10 %, explores on after a win |
| Red arrows | `devtools/survival/red_arrows.py` | Off-screen enemies by hue (they are pinkish red, BGR about 99/87/255; an RGB "blue < 90" rule missed them) |
| Teleport / statues | `devtools/outdoor_map/teleport.py`, `statue.py`, `devtools/genshin_finder/places.py` | Map → waypoint → teleport, checked at every step; quiet places; Statue of the Seven |
| Full team before a test | `devtools/learning_lab/restore_team.py` | Statue of the Seven, then each member's health checked by switching; plan B Barbara (Q + E) when the statue's healing pool is empty (it was, 2026-12-29); exit 1 if anyone < 94 % |
| Guarded live run | `devtools/learning_lab/guarded_run.py` | Restore → (known start) → explorer job → guard every 2.5 s (health under the limit twice → stop the explorer, shield, face away from the arrow, sprint, teleport, heal) → video → one result line |
| Fresh runs for model tests | `devtools/learning_lab/live_check_runs.py` | N runs, models only watch, filmed |
| Video → training dataset | `devtools/learning_lab/video_features.py` | Frames 2/s + labels (keys, way, camera, position, health, moved, stuck, new square), interpolated between notes |
| Model exam on fresh runs | `devtools/learning_lab/fresh_test.py` | Every wall model, trained on old runs, scored on runs no model saw; limits from the old data |
| Physics checks | `devtools/learning_lab/physics_checks.py` | Speed × time prediction, keys-without-movement, repeats of a failed try (place + direction) |
| Way eyes (walls) | `devtools/outdoor_obstacles/` (`advice.py`, weights `.dev-data/outdoor_obstacles/way_eyes.pt`) | "Is the way ahead blocked?"; watching only until the owner decides |
| VPT / BASALT experiments | `devtools/learning_lab/vpt_*.py`, `basalt_walk.py` | OpenAI VPT encoder (MIT) as pretrained eyes; files on `H:\botmmo\basalt` |
| Labeller | `devtools/labeler/` | People or AIs label pictures; **don't ask the owner to label now** (owner, 2026-12-28) |
| Knowledge | `bot_mmorpg.plugins.knowledge` + WebClone kb on `F:\botmmo-recordings\webclone-kb` | Wiki facts (bosses, talents, places); never committed |

## 5. Recipes that worked

**A guarded live test (the standard way now):**
```bash
cd /c/workspace/wt-outdoor
/c/workspace/BOT-MMORPG-AI/.venv/Scripts/python -u C:/workspace/BOT-MMORPG-AI/devtools/learning_lab/guarded_run.py \
  --explorer C:/workspace/wt-outdoor --seconds 300 --videos F:/botmmo-recordings/genshin-videos \
  --restore --stand-slot 1 --low 0.10 --any-places --play-mode berserker
```
Options: `--restore` full team first; `--known-start` teleport to a seen area; `--roam` no teleports (stay); `--any-places` teleport
to any waypoint (meets enemies; quiet places rarely have any); `--play-mode exploration|farming|berserker|levelup`;
`--stand-slot 1` = survival engine (`--fighter-level 40` optional; fixed in ultimate c435c317). Runs end early on a teleport: loop them until the
time is used. The survival numbers are under `"engine"` in the explorer's last `{"stopped": ...}` line of
`.dev-data/game_sessions/<job>/log.txt` (`threats, won, lowest_health, team.fell, team.healed, heal_failed, log`), not in the old
guard's `"survival"` block (that one does not fight while the engine is on, by design).

**Emergency by hand** (health low, enemies around): Noelle `3` + `e` (shield) → turn away from the nearest red arrow
(`mouse dx = (arrow+180) * 11.5`) → `drive w+shift 3 s` → `teleport.go(..., known=True)` → Barbara `4`, `q`, `e`. If a revival
window opens (a fallen member was selected), confirming uses a food item: allowed only to keep the team alive, report it.

**Fresh model test:** `live_check_runs.py` (models watch) → copy the videos into their own folder → `video_features.py --videos
<folder> --runs .dev-data/game_sessions --calibration ... --out .dev-data/datasets/genshin-fresh` → `fresh_test.py` → delete the
test videos.

## 6. How to test fairly (design v2, after a failed test on 2026-12-29)

1. **Survival gate first**, before any model is measured: red arrows found ≥ 90 % / false ≤ 5 % on recorded frames; enemy bars
   found ≥ 85 % in day, evening, night and fire light; 10 small fights live: 0 deaths, 0 revival items, lowest health of every
   fight reported, ≥ 8/10 won or left safely, faces the nearest arrow within 2 s; 3 escapes safe in ≤ 20 s.
2. **Model test**: 8 runs × 5 min, survival on, 4 seen + 4 new areas, same starts for old and new versions; file hashes, limits and
   the pass rule written **before** the first run; truth only from what happened (moved / stood still with keys pressed / fell);
   ≥ 150 stuck and 1,500 open pictures per group or no verdict; a run ended by a menu, death or cut-scene is a failed run, repeated
   from the same start; time of day and weather recorded.
3. **Every test starts with the whole team at full health** (`--restore`). Delete the test videos afterwards.

## 7. Where it stands (2026-12-29/30)

| Area | Result | Verdict |
|---|---|---|
| Walls on recorded walks (21 later walks) | deployed way eyes AUC 0.97, 90 % found, 7 % false | works |
| Walls on fresh runs in new areas | AUC 0.86, ~30 % false alarms (old limits) | thresholds don't carry over |
| VPT (Minecraft-pretrained) eyes | frozen 0.84-0.89, fine-tuned 0.85-0.94, untrained 0.67-0.82 | pretraining helps every time |
| Physics: speed × time, 2 s ahead | 1.5 px error vs 4.7 px "stays put" | useful |
| Physics: keys without movement | catches 14 % of stuck moments, 1.8 false/min | not enough alone |
| Repeats of a failed try (same place + direction) | 7.5 % of stuck moments | failed-try memory = cheap gain |
| Exploring, no quiet teleports | 88 new squares in 8.5 min | works, rocks remain the main stop |
| Survival with restore + guard | runs at 99 % health, 0 deaths, but enemies rarely met | not yet a real test |
| First real fight (survival engine, berserker) | won 1, ~2 min, ~25 face↔engage cycles, lowest 37 %, **1 member fell**, 1 heal failed | not safe yet |

## 8. Known bugs and open problems (pick from here)

1. **Someone fell and a heal failed in the first engine fight**; the engine log had empty rows at those moments. Find who/why.
2. **Fights loop face↔engage** (enemy leaves the view after each attack): keep the target in view (camera follow, distance).
3. **Enemy-bar finder fails in evening light** (0 found next to two hilichurls) and next to the team list.
4. ~~Connector bug: `stand_slot` + `fighter_level` made the explorer exit~~: fixed in ultimate (drive_explore accepts `--stand --level`).
5. **Rocks**: "could not leave the rocks in four tries" ends many runs; add a failed-try memory and detours by the minimap.
6. **Quiet places** are few and mapped; enemies are rarely met there. A fight drill needs a start beside a small camp
   (`devtools/outdoor_map/CAMPS.md`).
7. **Way eyes in new areas**: recalibrate per area before they may steer; more varied data (areas, daytime, weather).
8. **Drive F: (USB) can disconnect**: scripts must create the video folder before starting the explorer (guarded_run does).

## 9. Coordination with the other sessions

- **BOT session (orchestrator, cloud)**: owns the explorer, survival engine and merges; send it bugs with numbers.
- **Studio session**: videos only. **PC session**: the only one that touches the game.
- Messages: `messages.py post "PC -> bot: ..." --from pc --to bot` (through `hf_ipv4.py`); board: [genshin-work-board.md](genshin-work-board.md);
  all sessions: [PROGRESS.md](PROGRESS.md); lessons: [lessons-learned.md](lessons-learned.md).
- Research notes and long logs go to the private dataset `ruslanmv/bot-mmorpg-ai-research` (`devtools/windows_pc/research_log.py
  add "one line"`), not into git.

## 10. Lessons that cost time (read before acting)

- Read the shared messages before starting: the orchestrator often has already fixed or forbidden something.
- Check an edit really applied before starting a live run (a silent failed patch wasted three runs).
- The engine's numbers are under `"engine"`; the old guard reports `fights: null` while the engine fights.
- A statue's healing pool runs empty: check each member's health after it.
- Turning: 11.5-15 mouse counts per degree; a 420-count turn is only ~36°.
- Colour rules in RGB break in different light; use hue (HSV) and test in evening and night pictures.
- Offline numbers were optimistic: always confirm on fresh runs in new areas before trusting a model.
