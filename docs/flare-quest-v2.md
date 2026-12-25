# Flare v2 — teach a whole quest, the AI repeats it alone

## Owner decisions (2026-12-24, via the AI Video Studio; full design in ruslanmv/ai-video-studio
## `docs/FLARE_QUEST_STRATEGY.md`) — these replace the draft "journey" rule below (no agent existed yet)
- **Quest "Krolan's Missing"** (Empyrean campaign): accept from Udana in Perdition Harbor (`emp_krolan_init`) →
  Salted Field → Perdition Mines (combat), Krolan's key (`emp_krolan_key`) → his chest, the emerald
  (`emp_krolan_emerald`) → back to Udana (`emp_krolan_finish`). Score = the save file's `campaign=` flags (written on
  every map change and on quit); the model never sees them.
- **Teacher:** a scripted teacher in the cloud: position from Flare's own developer overlay (`dev_mode=1`,
  `dev_hud=1`; OCR of that one area), routes by A* on each map's collision layer between per-step waypoints, attacks
  near enemy health bars, potion below a threshold, interacts to accept/report. The overlay area is **masked** in every
  recorded picture and in Play. The teacher must finish the quest reliably itself first (success over 10 runs).
  15-20 lessons with different seeds.
- **Student:** screen + a few recent frames + the quest step read from what a player sees (map name, quest log);
  DAgger, 2-3 rounds. Builder: this BOT session; filming: the AI Video Studio (30 fps capture + per-step events).
- **Final test:** 10 fresh runs, new seeds, 15 minutes each; reach rates per step; baselines random keys and blind
  replay of the best lesson. **Pass: ≥ 6 of 10 runs finish the quest AND more finishes than blind replay.** Partial
  results are reported as partial. **Milestones:** M1 accept (no combat), M2 key, M3 whole quest.

---
## Draft before the owner's decisions (kept for the record; superseded)

Owner's request: "teach once how to do a quest and the AI must reproduce the full quest alone". Flare (free, GPL; art
CC-BY-SA) is the existing test world; v1 only *recognises* screens (`autoteach-flare-screens`).

## The mission
**Journey to Perdition Harbor:** from the start of a new game on *Arrival*, walk to the exit to the *River Trail*
(tile 38,34), cross the River Trail (80 tiles wide) to its east exit (tile 78,25), arrive in *Perdition Harbor*.
- **Finish line from the game's own state:** Flare writes the current map into the save file (`avatar.txt`, `spawn=`)
  on every map change. Probe (2026-12-24): holding S 4 s then D 4 s took the character out of Arrival and the save
  read `spawn=maps/river_trail.txt,7,5`. Success = the save reads `maps/perdition_harbor.txt` within **4 minutes**.
- Legs (reported): reached River Trail; reached Perdition Harbor.

## Teach once, repeat alone
- **Teach:** one demonstration of the whole journey, recorded as pictures + keys (the app's "I'm the teacher" format,
  10 pictures/s). In this sandbox the demonstration is driven once by hand (keys chosen while watching the screen),
  as a player would; it is never edited afterwards.
- **Repeat:** "visual teach and repeat": at each step the agent compares the current picture with the lesson's
  pictures near its current place in the lesson (a small window that only moves forward), picks the best match,
  presses the keys the teacher pressed there, and moves its place forward. Pictures only (no positions or game data).
- **Baselines:** `replay` (the lesson's keys pressed blindly by the clock, from the same start) and `random`
  (a random direction key every second).

## Test (run once, after the agent is frozen)
- **10 fresh starts** (new game state each time; different start delays of 0-3 s and the game's own randomness).
- **Pass:** the agent reaches Perdition Harbor in **≥ 8 of 10** starts **and** more often than `replay` and `random`.
- Honest limits stated up front: one route on fixed maps (no generalisation to other maps claimed); fights are not
  part of the lesson (if enemies block the way, that counts as a failure).

## Progress (2026-12-24, night)
- Leg 1 (Arrival → River Trail) is trivial by keys (S 4 s, D 4 s): the save records `maps/river_trail.txt`.
- River Trail by hand (keys chosen from screenshots): the character stops at cliff edges; slow.
- `devtools/flare_quest/route.py`: the shortest walkable route from the map's collision layer (88 tiles, 27 straight
  segments). Played open-loop by time (4 tiles/s) it walks far along the river but drifts and misses the exit, so a
  timed key list is not a good enough teacher.
- Next: a **closed-loop teacher** that reads its own position from the **minimap** (the whole 80x40 map is shown, the
  player is a white dot, enemies red dots) and follows the route; record that run as the one lesson; then the
  teach-and-repeat agent (pictures only) and the test. `devtools/flare_quest/probe.py` runs key plans with screenshots.

## M1 progress (2026-12-24, night)
- `dev_mode=1` (set in the run's own profile copy before the game starts) draws only a crosshair at the hero; the
  position text did not appear by itself (screenshot checked). Next: find the dev-HUD toggle / console command that
  prints the hero position; fallback: the minimap's white player dot (whole 80x40 River Trail fits the minimap).
- Reusable: `route.py` (A* on collision layers), `probe.py`; leg Arrival → River Trail by keys (S 4 s, D 4 s).
- **Hero position found (2026-12-25 00:xx UTC):** with `dev_mode=1`, F5 opens Flare's Developer Console; a right-click
  inspects the tile under the cursor, and the camera keeps the hero at the screen centre, so inspecting the centre
  prints `Entity: Ichijo | X=20.5, Y=20.5`; tesseract OCR reads it exactly. (The console's event commands could
  teleport; the teacher never uses them.)
- **Teacher walking (`devtools/flare_quest/teacher.py`):** reads its position, follows an A* route that keeps away from
  walls (`route.route_clear`; a wall-hugging route got the hero stuck on a cliff corner), tries a neighbouring direction
  when stuck, and ends an exit leg only when the save file shows the new map. **First run: Arrival → River Trail in 23 s,
  River Trail → Perdition Harbor in 106 s** (save file: `maps/perdition_harbor.txt`). Next: find Udana, talk, accept.
- **M1 reached by the teacher (2026-12-25 ~00:45 UTC):** walk to Udana, click her, "Talk", click the dialogue's next
  arrow through her lines, step back onto the harbour's west exit (map change = save): the save file reads
  `campaign=empyrean_backstory,emp_krolan_init,emp_arrival`. `devtools/flare_quest/quest.py` runs it with per-step
  events (`events.jsonl`, times) and a result; reliability over 10 runs is being measured before any lesson is recorded.
- **Teacher reliability, M1 (2026-12-25 ~02:00 UTC): 10 / 10 runs accepted the quest** (save file shows
  `emp_krolan_init` every time), 181-201 s per run. (A first batch failed to open the game window on every other run:
  the previous run's virtual screen was still there; fixed before this batch, which is the one reported.) Data:
  `docs/flare-quest-results/teacher-m1.jsonl`, one run's per-step events with times:
  `teacher-m1-run00.events.jsonl`. Next: record 15-20 lessons (pictures + keys, developer-console moments left out,
  its area masked), then the student (recent frames + quest step) and DAgger.

## Student M1 test (rule written 2026-12-25 ~02:30 UTC, before any student is trained)
- Lessons: 16 teacher runs recorded with `quest.py --lessons` (pictures while the console is closed; only the 16 px
  dev crosshair masked; labels none / 8 directions / clicks on an 8x6 grid).
- Student: trained with the product's AutoTeach pipeline (`train_from_sim.py flare_quest`, plan check, held-out test,
  gate). Plays from pictures only (`student.py`): no developer console, no positions, no save-file reads to decide.
- Test, run once after freezing: **10 fresh runs**, 5 minutes each; success = the save file shows `emp_krolan_init`.
  Baselines on 10 runs each: `replay` (lesson00's actions by its own order, ignoring the screen) and `random`.
- **M1 passes if the student accepts the quest in ≥ 6 of 10 runs AND in more runs than `replay`.** (The owner's
  final-quest rule, applied to the first milestone.) Otherwise more lessons / DAgger, then a new frozen test.
- **Lessons v1 refused by AutoTeach's data check (2026-12-25 ~03:45 UTC):** "severe class imbalance (> 20x)": 1,235
  pictures of walking down-screen vs 6-14 per click (one picture per click). The check was not loosened. Lesson design
  changed before any training: two actions instead of grid clicks — `interact` (click the spot just in front of the
  hero, where a person you face stands) and `converse` (open Talk, click through the lines); the teacher pauses 1 s
  before each (~10 pictures each); actions with < 30 pictures are left out and common ones thinned to 6x the rarest
  (AutoTeach's own balancing). Teacher with the generic interact spot: still accepts the quest. 16 lessons re-recorded.
  (Recording batch 1: 14/16 teacher runs succeeded; the 2 failures did not reach the harbour in time.)
- **Generic interact fixed (2026-12-25 ~05:00 UTC):** a fixed "in front of me" click missed Udana when the hero stopped a
  little off (2 of 3 recording runs failed); lining up with short taps did not settle (half a tile per tap, an anvil
  next to her). `interact` now clicks in front of the hero and, if no conversation window opens (its red close button),
  tries a few points around it, as a player clicks again; teacher and student use the same action. 3/3 runs accepted.
  The 16 lessons are recorded with this design.
- **Student frozen before the M1 test (2026-12-25 ~06:45 UTC):** 13 successful lessons (of 16 recorded; 3 teacher
  runs missed), 3,791 pictures; AutoTeach gate accepted: held-out macro-F1 **0.86** vs 0.04 guessing (job_dbab66d821ce).
  model.pth sha256 `e9b9ce1b1e1a9e85745761a5f15469142633a2a87f35b543ca7cee066e46936e`. Test now: student 10 runs, replay (lesson00) 10, random 10.

### Student M1 test — run once (2026-12-25, ~07:00-08:20 UTC): **FAIL**
| Policy (10 runs, 5 min each) | Accepted the quest (save file) | Reached Perdition Harbor | Reached River Trail |
|---|---|---|---|
| **student** (pictures only) | **0 / 10** | **8 / 10** | 10 / 10 |
| replay (lesson00, blind) | 0 / 10 | 0 / 10 | 10 / 10 |
| random keys | 0 / 10 | 0 / 10 | 6 / 10 |

Rule: ≥ 6/10 accepted AND more than replay → **FAIL** (0/10). What it shows honestly: the student learned to
**find its way from the pictures alone** — it reached the harbour in 8 of 10 runs (often in ~55 s, faster than the
teacher's ~150 s), which blind replay (0/10) and random keys (0/10) never did. It then walked back and forth through
the harbour's west entrance (dozens of map changes): in the lessons the teacher also walked out of that same entrance
*after* talking to Udana, and the entrance looks the same before and after the conversation, so one picture cannot
tell "go to Udana" from "leave". This is exactly the "same screen, different goal" problem in the owner's design.
**Next (new frozen test after the change):** give the student the quest step a player sees (after accepting, Flare
shows "Quest added" and the quest log; simplest honest signal: a small step input = "quest not yet accepted /
accepted" read from the quest-log screen area, or a few recent frames), and/or end the M1 lessons at the conversation
(saving by a map change is the test harness's job, not something the student must learn). Data:
`docs/flare-quest-results/m1-test-*.jsonl`.

## Student v2 (changes written 2026-12-25 ~04:50 UTC, before its lessons are recorded)
The M1 rule is unchanged (≥ 6/10 accepted AND more than blind replay); a new frozen test after these changes:
- **Lessons end at the conversation.** The teacher no longer walks back out of the harbour to make Flare save (that
  walk taught "leave by the entrance", which looks the same as arriving). The **harness** saves instead, the normal way:
  pause menu → Save & Exit (`game.save_and_exit`), for the teacher and for every test run.
- **Test runs** (student, replay, random) play their full 5 minutes; then the harness saves and the save file decides.
- Everything else as before (pictures only, same mask, same actions, same pass rule).

### Student v2 frozen before its M1 test (2026-12-25, 05:50 UTC)

- Lessons: 12 successful ones of the 16 recorded with the changes above (runs 01, 07, 09 and 10 did not accept the quest
  and are left out). 1,868 pictures, dataset `fq-m1-v3`.
- Training: `train_from_sim.py flare_quest … --effort balanced`, job `job_2059c3ad7b62`; held-out macro-F1 0.909
  (majority 0.044). Bundle weights sha256 `3a5500bb9a6c09da8a26fa85b5537dc35cbd05bb33924a52c01dd9217f5d0b16`.
- Test: `student.py --policy student --runs 10 --limit 300`, then blind `replay` of lesson 00 and `random`, once each.
  Rule unchanged: at least 6 of 10 runs accept the quest AND more than blind replay.

### Student v2 M1 test, run once (2026-12-25): **FAIL**
- Student: **0 of 10** runs accepted the quest (needed 6). It reached Perdition Harbor in 3 of 10, fewer than v1's 8.
- Blind replay: 0 of 10 accepted, random keys: 0 of 10; neither ever reached Perdition Harbor (student: 3 of 10). A pause of
  the cloud machine split these runs: replay 9-10 and all random runs were made later the same day, two games at a time.
- A better held-out score (0.909 vs 0.86) did not mean better play. Ending the lessons at the conversation was not enough.
- Next: give the student memory (recent pictures or the quest step), or correction lessons where the teacher takes over
  from the student's own mistakes. New frozen test after that; the rule stays.
