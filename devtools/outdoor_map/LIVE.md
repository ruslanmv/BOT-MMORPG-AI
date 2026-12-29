# Live mapping in a real game window (development, 2026-12-27)

How the first live run was done, so a later session can repeat it exactly. Everything stays on the owner's PC; nothing
of the game (pictures, video, account) goes into Git or a message, only numbers.

## Before anything: the owner's part
1. The owner switches input on for that one game (their own decision, their own account and risk; single player only):
   ```powershell
   [Environment]::SetEnvironmentVariable('BOTMMO_PC_CONTROL','1','User'); [Environment]::SetEnvironmentVariable('BOTMMO_PC_GAMES','GenshinImpact.exe','User')
   ```
2. Genshin Impact runs as administrator, and Windows lets keys reach it only from a program that does too. The session
   starts the helper and the owner answers Windows' question with Yes (that is Windows' rule, not a workaround):
   ```powershell
   Start-Process -Verb RunAs C:\workspace\BOT-MMORPG-AI\.venv\Scripts\python.exe -ArgumentList 'devtools\pc_control\host.py','serve','--exe','GenshinImpact.exe' -WorkingDirectory <checkout>
   ```
   It only presses keys and moves the mouse; pictures are taken without administrator rights. It stops on `host.py stop`, the Pause key, 12 quiet hours, or 15 minutes after the game closed.
   **One Yes a day is enough:** a new version of the explorer needs no restart of the helper, only `"current": false` in `game_session` status does.
3. **Keyboard mode:** with a controller connected, the game shows controller hints and ignored our keys (2026-12-27).
   Unplug the controller and move the mouse in the game once: the hints turn into keys.

## Steps (the session)
| Step | Command | What to check |
|---|---|---|
| Is the window there | `python devtools/pc_control/host.py send screenshot --out <png> --width 1920` | the game world, not a menu |
| Calibrate | `calibrate.calibrate(full, hint="genshin_keyboard", status={"health": [...]})`, save `calibration.json`, show `overlay()` to the owner | the owner looks at the overlay, then types yes in their own PowerShell window: `python devtools/outdoor_map/calibrate.py confirm <json>` (no program can do it for them) |
| Record | `live_record.py --calibration <json> --seconds 40 --out <folder>` | five pictures a second, all "ok" |
| Explore | `explore_live.py --calibration <json> --steps 15 --out <folder>` | `steps.jsonl`: `went` close to `way`, health steady, `walking_hud` near 1 |
| Map | `mapper.build(recording.frames(<folder>/recording), events)` | positions follow the walk, no jump |

## What the first run taught (each is in the code with its date)
- The game moves and resizes its minimap with the input mode: one calibration per mode (`calibrate.HINTS`).
- The automatic circle finders (bright ring, disc edge, refine near a hint) all missed on the real minimap (icons, a
  see-through border). A person measures it once and the owner confirms; the layout is then used as it is.
- The numbers on the health bar cover its middle: the fill is read from its top and bottom rows (49.5% read, 49.3% true).
- The minimap stays north-up; matching works on it (a 2-second walk measured, a camera turn measured as no move).
  One walk moves the map only about 2 pixels a second: the made-up area's numbers (`mapper.Settings`) do not fit it yet.
- Holding S made the character turn round and walk into a lake. Never walk blind: look at the minimap's water first.
- The camera turns by itself while walking sideways, so a key does not keep its compass way: the camera direction is read
  from the minimap's view cone before every step (`explore_live.heading`, about 0.07-0.09 degrees per mouse count).

## The same through the connector (built 2026-12-27)
`game_session` start (the owner approves Windows' question) → `game_state` → `game_explore` (a background job) →
`game_job` → `game_map`. The calibration the tools use is `.dev-data/game_sessions/calibration.json`.

## Known weak spots (2026-12-27)
- Among many rocks, stepping straight back led onto the next rock and the explorer stopped after 3 steps. Fixed the same day:
  it lets go and leaves towards the nearest road on the minimap (`road_way`), never towards the rock, up to three tries.
  Live, in the same rocky place: 25 of 25 steps, 3 rocks left that way, 107 minimap pixels walked. It still wanders inside a
  small area (farthest point 27 pixels from the start): the choice of new places is the next weak spot.
- One picture per step (about 1 s): stuck and wall are judged per step, not continuously. Next: the loop in the helper.
- While the character walks, every new picture is checked (`explore_live.Guard`): water close by lets go of the keys at once,
  falling health or a missing walking HUD after two pictures. The helper also lets go when another window comes to the front, on
  the stop file and on the Pause key. **Tested with made-up pictures only; first live check still to do** (`let_go` in steps.jsonl).
- The map's settings come from the made-up area; Genshin's minimap moves about 2-7 pixels per step.

## Review from the cloud, without the game (2026-12-27)
`pretend.py` runs the real explorer in a made-up minimap area with a fake helper, in seconds: `python devtools/outdoor_map/pretend.py --worlds 1-6`.
It finds mistakes in the logic; its numbers are **not** Genshin results. Four mistakes found and fixed, each with a test that failed before
(`tests/test_outdoor_pretend.py`):
1. **The saved map was erased** when a run started at a place that was not recognised. Now a new map gets its own file (`area-2`, ...), and a run tries all of them.
2. **Known ground was not recognised** when a run started far from where the last one ended: only the 8 nearest key pictures were tried. Together with 1 this lost the map.
3. **Good targets were given up:** after step 4 the distance was compared with the last step (3 pixels closer was "not closer"), not with 4 steps ago.
   A target that led in circles could also be chosen again at once.
4. **The gap between two runs counted as walked**, so ground nobody saw looked explored.

Two improvements after that:
5. **One unreadable minimap no longer ends the run.** It looks again, then takes one short step back onto ground seen before (never into water), at most three times a run.
6. **A long walk stays known from its start.** Up to 300 key pictures, thinned evenly, instead of the newest 60; saved at a quarter of the size, exactly the same numbers.

**Before and after, on 40 made-up areas not used while working on it (101-140, 40 steps each):**

| | PC branch 1611028 | With all six changes |
|---|---|---|
| Ended as "lost" | 14 | 10 |
| New squares, average | 33.2 | 36.1 |
| New squares a minute | 12.75 | 12.75 |
| Largest error of its own place | 1.5 pixels | 2.2 pixels |

12 areas better, 23 the same, 5 slightly worse. The gain comes from the runs that no longer stop early.

**What limits the speed is walking, not choosing:** at 2 minimap pixels a second, 15 new squares a minute is the most possible, and it already gets 12.75. To explore
faster in the real game, try sprinting on a clear road (watch the stamina), not a cleverer choice of ways.

**Still open:** 10 of 40 made-up runs end as "lost" although the right move was usually found, with too few agreeing points (14 are needed). The made-up ground has few
details, so this may be its fault. Please write down the points and agreeing points when a real run is lost; only then change that limit.

**A wrong camera reading (2026-12-27, pretend world, 40 fresh areas 201-240, 40 steps).** The live run that walked 107 pixels but stayed within 27 could come from this:

| Camera reading | Farthest from the start, before | with `memory.Compass` | New squares, before / with |
|---|---|---|---|
| right | 208 | 208 | 35.9 / 35.9 |
| 30 % of the readings 20-60 degrees off | 196 | 193 | 35.9 / 36.9 |
| always 90 degrees off | 124 | 207 | 36.3 / 37.7 |

`Compass` compares the way the keys should have led with the way really walked. When three or more of the last five steps agree on the same difference, the reading is
corrected; a right reading is left alone. `steps.jsonl` shows it: `camera` as read, `camera_fix` the correction. **Not proven in the game.** To check it on a real run: if
`went` differs from `way` by about the same angle in most steps, the reading was wrong.

**The guard in the pretend world** (areas 201-240, asked ten times a second of walking):

| Areas | Guard | Let go | New squares | Time in water, all 40 runs |
|---|---|---|---|---|
| normal | on | once (water) | 35.9 | 0 s |
| normal | off | - | 35.9 | 0 s |
| three times as many lakes | on | 4 for water, 1 for not walking | 34.1 | 0.8 s |
| three times as many lakes | off | - | 34.2 | 4.7 s |

All five water alarms had real water ahead: once within 4 pixels, four times about 30 pixels away (15 s of walking, so early). None was a false alarm without water, and they cost
no new ground: keep the 0.2 limit. Health was not tried: nothing attacks in this world.

## Running the test suite on this PC
`tests/test_teach_all_keys.py::test_windows_reads_every_key_and_tells_ours_from_yours` sends real keys and fails while a game
that runs as administrator (Genshin) is the window in front: Windows does not let an ordinary program's keyboard hook see keys
meant for an administrator window (checked 2026-12-27 on ultimate without these changes too). Run the suite with the game
closed or another window in front.

**Trying a walking loop without stops (`drive`) in the pretend world.** `World.send("drive", keys=["w"], seconds=1.0)` answers like `host.py`: the character walks on during
every look, sleep and thought (all time comes from the pretend clock), the keys run out after 1.5 s at most unless renewed, any other step or no keys lets go, and after
`World.other_window()` the next `drive` is refused once. To read afterwards: `World.driven` (seconds walked), `World.ran_out` (how often no renewal came in time), `World.swam`.
Only the pretend side exists here; no driving explorer has been tried yet. The explorer with `hold` gives the same numbers as before (areas 201-210).

**Lost although the place was found (2026-12-27, pretend world).** Of the 12 lost walks in areas 201-240, 11 were on known ground, 1-7 pixels from a key picture, and the best
match pointed to the right place. In 10 of them too few marks agreed (7-13, the rule asks for 14, or they sat too close together); in one the error was too large. (226 was not
examined.) Looking again from the same spot sees the same marks. So `locate(near=...)`: within the few pixels the character can have walked since the last sure place, 9 marks are
enough, counted over the nearest key pictures together, two of which must agree.

| | Before | With `near` |
|---|---|---|
| Lost, 40 fresh areas (471-510), 150 s | 8 | 5 |
| New squares a run | 42.0 | 43.6 (10 better, 29 same, 1 worse) |
| Largest place error | 3.2 px | 3.2 px |
| Accepted at a wrong place: other area, or 16-45 px away | - | 0 of 1,440 |
| Accepted at a look-alike crossing, last place 16-40 px away | 96 of 96 | 0 of 96 |
| Accepted after being carried from one twin to the other | 96 of 96 | 96 of 96: nobody can know |

A first version without the two-pictures rule was wrong: the ring and the view cone stand still on the screen, looked like "not moved", and pulled the place 8 pixels off in area 451.
With only one key picture (the first seconds) the new rule cannot help.

## Later: a smart brain through OllaBridge (owner, 2026-12-27)
The fast loop above needs no AI model: minimap, map, steps, keys and the safety checks run on the PC and cost nothing.
A picture-reading model behind OllaBridge (Local first; Cloud only with the owner's yes, e.g. a Grok route) can answer the
slow questions a few times a minute: where is the quest marker, is that an enemy, is this a dead end. Plug it in at
`explore_live.main()` where the way is chosen, as one more score, never in place of the safety checks.

## Walking without stops, `drive_explore.py` (2026-12-27)
The review fixes are in it too: several maps, no counted gaps, look again when the place is lost, camera correction, a watch on every
short walk, and only the owner confirms the calibration. A target is now compared with 8 seconds ago (before, every target was given up).
Made-up areas 101-108, 90 seconds each: 19.7 new squares a minute (18.0 when the camera reading is always 90 degrees off), 2 of 8 lost,
never in water. The explorer with stops got 12.75 on other made-up areas. **Not a Genshin result.**
Which of our other games help here, and the plan for an enemy detector: `docs/genshin-toolbox.md`.

## Teleport to a new area (2026-12-27)

`teleport.py`, switch `teleport` in `game_explore` (`--teleport`): after 90 s with nothing new (roads and old trails tried
first), the explorer opens the big map (M), picks an unlocked waypoint (blue diamond) far from the areas explored before,
clicks it, checks that a "Teleport Waypoint" panel opened, presses F and waits for the walking screen. Any failed check:
Escape until the walking screen is back (one at a time: a second one would open the game's menu), no teleport; if it does not come back, the
run ends. It jumps only with nobody near, nothing lost for 10 seconds and at least half the health. Each area keeps its own memory (`memory/main-area<n>`, `memory/area.json`); the run stops
after a jump, start it again to explore there. The map icons it compares with are cut from the owner's pictures and stay in
`.dev-data/game_sessions/map_icons` (make them again from a picture of the open map and of a waypoint's panel).
Live: one jump from the Starfell Lake beach to the Brightcrown waypoint, every check passed; first run there 4.5 new squares
a minute, stopped by rocks after 4.6 minutes.

## Rocks and the walking screen (2026-12-27)

Most "could not leave the rocks" stops were not rocks: the walking screen is recognised by the skill corner, which changes
with cooldowns and with the character in front, so a finished escape looked like climbing. `explore_live.Hud` learns the
corner while walking is surely going on (two alike looks in a row; the first look is always kept). A red (low) health bar is read as low health, not as "not seen". Live after both
fixes: 7 minutes, 11 rock escapes all located again, no stop; then an automatic teleport; the next area 73 new squares in
4.6 minutes (15.8 a minute), stopped correctly when an enemy took a third of the health.

**Low health pictures.** The walking explorer keeps up to 20 whole pictures of red or unreadable health bars in `low_health/` of the run
(they never leave the PC). On 2026-12-27 the reader was right on 81 of 83 real pictures, 2 too low, none too high, but every one of them
was at 35% or more: how well it reads a red bar in the game is not known yet. After the next run, check these with `health_audit.py`.

## The camera looks where the character walks (2026-12-27)

The owner saw the character run sideways: the way was made with W, A, S or D and the camera stayed. Now the camera turns towards the way
while the keys stay down (`drive` has `turn`), once the way stood on two looks. `--still-camera` gives the old
walking back.

- **The helper must be started again once** (the owner clicks Yes): an old one does not know `turn`. The run then says
  `"camera": {"helper_can_turn": false}` and walks as before.
- The bright view cone on the small map turns too and hides other marks, so a picture of the place is kept every 30 degrees. When the place is not
  recognised, the camera turns to look from another side instead of trying the same picture again.
- While running from an enemy the camera is left alone: it must see whether the enemy still follows.
- **First live run: it failed.** 186 turns in 3 minutes, back and forth, 69% of the looks still sideways, 2.7 squares a minute (still camera from the same
  place 1.0; little new ground there). The way changed every 3.8 s, a step took half a second, and turns of 12 degrees never caught up. The pretend world
  did not show it, because there a look costs 0.1 s and the way seldom changes. `checks/camera_compare.py forward 31 33 slow jumpy` repeats it: 51-68% sideways.
- **Second version:** the whole turn at once, then the way is kept for 3 s unless there is water or it is stuck. The same check: 11-15% sideways, 31 turns
  instead of 139. Fresh worlds 701-708 at the PC's speed: 8 of 8 finished, 18.7 squares a minute, 1-5% sideways; still camera 7 of 8, 19.0.
  **Second live run (2026-12-27, ec5b1ea, new area):** 3 minutes, 69 turns, **15% of the looks sideways** (69% before), no swinging, 6.3 new squares a
  minute, health 99%, 91 camera jumps not believed. Left to do: 13 recoveries, and a turn took up to 0.85 s (0.3 s of it was bringing the game to the front
  again before every step: removed). Then the still camera from the same place met an enemy: health 99% to 25%, **the escape brought her away at 22%.**
- **The per-second numbers of that run showed a second cause:** the camera reading was at times the opposite of the truth for up to 5 seconds
  (it said south-east while the character walked west; 261 to 138 degrees in a second without a turn). `memory.View` now follows the camera: known turns
  are added, a jump is believed only when the walked way agrees or after 25 looks. `camera_compare.py forward 31 33 slow mirror`: version 2 without
  it 37-40% wrong readings and 7.5 squares a minute, with it 0% and 17-18. The made-up disturbance is a guess at the real one.
- **Smooth turns (owner's wish, for clean videos):** a turn starts and ends gently, 45 degrees in 0.4 s, half round in 0.8 s. Pretend worlds 801-803:
  19-20 squares a minute, 1-2% sideways. Not yet seen in the game; it needs helper version 4 (one Yes).
- **Getting lost:** in the pretend worlds the place was right within 2 pixels when it was given up; too few marks on the small map agreed. `--faint-marks`
  also uses marks that hardly stand out: the same place from another side is known in 131 of 144 tries instead of 107, no wrong place in 4968; but on
  nine fresh worlds the difference was small (1 miss instead of 2) and exploring was not faster (18.6 and 19.4 squares a minute). Off until
  `checks/recorded_camera.py` has compared both on real recordings on the PC.
- Lost in the first 20 s of a new map: the map begins again from there (at most twice), because she has hardly moved.

## The first night alone, 2026-12-27/28 (owner asleep, exploring only, no fighting)

Times are UTC. New squares per minute; "climbs" = left a rock (or water, or a false alarm) and found the place again.

| Start | New squares | per minute | Climbs | Sideways | Health at start | End |
|---|---|---|---|---|---|---|
| 23:22 | 0 | 0.0 | 1, stuck | - | 60 % | boxed in by rocks, two level 16 slimes beside her |
| 23:25 | 27 | 5.6 | 13 | 16 % | 60 % | teleported to a new area: inside Stormterror's Lair |
| 23:30 | 47 | 17.7 | 4 | 4 % | 60 % | hit, walked away in 15 s |
| 23:41 | 74 | 14.8 | 7 | 6 % | 99 % | full 5 minutes |
| 23:47 | 11 | 11.0 | 1 | 14 % | 96 % | hit, not outrun in 40 s, 43 % left |
| 23:48 | 2 | - | 0 | - | 67 % | hit again at the start |
| 23:49 | 1 | - | 1 | - | 53 % | hit again; three of four characters fell between and after these runs |
| 23:55 | **89** | 17.8 | 7 | 6 % | 92 % | full 5 minutes, from the statue at Windrise |
| 00:01 | 9 | 3.5 | 17 | 16 % | 92 % | hit, no free way, **teleported away with the enemy near** |
| 00:04 | 15 | 15.8 | 0 | 8 % | 86 % | hit, walked away in 24 s |
| 00:07 | 63 | 12.6 | 11 | 9 % | 75 % | full 5 minutes |
| 00:12 | 32 | 6.4 | 13 | 9 % | 74 % | full 5 minutes, same area |
| 00:18 | 25 | 5.0 | 13 | 12 % | 74 % | full 5 minutes, same area |
| 00:23 | 37 | 7.4 | 11 | 12 % | 74 % | full 5 minutes, same area |
| 00:29 | 40 | 8.0 | 7 | 13 % | 74 % | full 5 minutes, same area |
| 00:34 | 9 | 2.3 | 8 | 11 % | 73 % | nothing new for 90 s: teleported to a new area |
| 00:39 | 71 | 17.2 | 7 | 8 % | 73 % | turned away from bars 7 times; the map pin was no waypoint |
| 00:48 | 0 | 0.0 | 6 | 32 % | 99 % | among rocks; the same wrong pin |
| 00:51 | 71 | 14.2 | 9 | 6 % | 99 % | full 5 minutes |
| 00:57 | 70 | 14.0 | 7 | 8 % | 99 % | full 5 minutes |
| 01:03 | 14 | 3.3 | 16 | 15 % | 93 % | jump at 150 s failed on the pin; hit, teleported away |
| 01:08 | 40 | 8.0 | 13 | 10 % | 88 % | full 5 minutes |
| 01:13 | 31 | 6.1 | 13 | 12 % | 88 % | full 5 minutes |
| 01:19 | 50 | 10.0 | 10 | 11 % | 88 % | full 5 minutes, turned away from bars 17 times |
| 01:26 | 27 | 8.0 | 4 | 12 % | 83 % | followed for 26 s; no new quiet place to jump to, 73 % left |
| 01:31 | 0 | - | 0 | - | 60 % | attacked while healing, another character on the field: the loop ended itself |
| 01:36 | 68 | 19.3 | 5 | 6 % | 99 % | fastest run; one hit took her to 60 %, walked away in 17 s |
| 01:41 | 0 | 0.0 | 3 | 33 % | 60 % | on a rock, no new quiet waypoint |
| 01:44 | 19 | 3.8 | 13 | 12 % | 67 % | full 5 minutes in used-up ground |
| 01:49 | 11 | 2.1 | 10 | 10 % | 99 % | the same |
| 01:55 | 85 | 17.0 | 4 | 7 % | 97 % | full 5 minutes, turned away from bars 15 times |
| 02:00 | 30 | 6.0 | 14 | 13 % | 96 % | full 5 minutes; no more videos, the drive is full |
| 02:06 | 6 | 2.0 | 25 | 26 % | 88 % | 25 climbs in 3 minutes, third teleport try worked (area 8) |
| 02:09 | 39 | 7.8 | 8 | 10 % | 87 % | full 5 minutes |
| 02:15 | 28 | 5.6 | 11 | 11 % | 87 % | the same area |
| 02:21 | 11 | 2.2 | 8 | 12 % | 87 % | the same area |
| 02:26 | 3 | 0.6 | 10 | 12 % | 86 % | the same area, finished |
| 02:39 | 0 | - | 0 | - | 86 % | the used-up area was remembered: jumped at once (area 9) |
| 02:40 | 65 | 13.0 | 6 | 11 % | 86 % | full 5 minutes, turned away from bars 44 times, no hit |
| 02:45 | 5 | 2.8 | 3 | 20 % | 85 % | at Starfell Lake, enemies near the statue; a small hit, walked away in 12 s |
| 02:49 | 80 | 16.0 | 8 | 5 % | 77 % | full 5 minutes |
| 02:54 | 48 | 10.7 | 18 | 12 % | 75 % | many rocks, jumped out by itself (area 10) |
| 02:59 | 42 | 8.4 | 8 | 16 % | 75 % | full 5 minutes, turned away from bars 84 times, no hit |
| 03:05 | 0 | 0.0 | 1 | 22 % | 75 % | stood in tall bushes, taken for climbing; the jump had to wait for its minute |
| 03:07 | 62 | 11.3 | 9 | 8 % | 75 % | jumped out of the rocks by itself, back to a known waypoint |
| 03:13 | 19 | 3.8 | 8 | 11 % | 75 % | full 5 minutes in known ground |
| 03:19 | 10 | 2.0 | 12 | 13 % | 75 % | the same, no waypoint in reach |
| 03:25 | 4 | 0.8 | 9 | 16 % | 75 % | the same |
| 03:30 | 0 | 0.0 | 9 | 17 % | 75 % | the same, still without the way out of 93c2502 |
| 03:36 | 1 | 0.4 | 5 | 15 % | 75 % | first hop to a known place: landed in area 10 |
| 03:39 | 3 | 1.3 | 3 | 13 % | 75 % | second hop: area 10 again (two mistakes, fixed in d31e32e) |
| 03:47 | 2 | 1.2 | 3 | 50 % | 75 % | the walking screen was not back 35 s after the jump; the PC's own jump went on |
| 03:50 | 73 | 14.6 | 8 | 9 % | 75 % | new area 12, turned away from bars 34 times, no hit; first full run with video |
| 03:56 | 49 | 11.8 | 9 | 9 % | 73 % | out of the rocks back to area 10 (Springvale), used up |
| 04:01 | 0 | 0.0 | 8 | 15 % | 72 % | 5 minutes in old ground |
| 04:10 | 1 | 0.2 | 9 | 13 % | 72 % | the same, first run with the way over several waypoints: none found |
| 04:16 | 0 | 0.0 | 2 | 15 % | 72 % | the same |
| 04:21 | 0 | 0.0 | 5 | 16 % | 72 % | the same; 5 jumps tried, 0 worked: refused places, pins without a panel, nothing far enough |
| 04:27 | 0 | 0.0 | 10 | 13 % | 72 % | the same, on dbb6c6a; then the PC jumped by hand to a "Starfell Valley" waypoint at x = 968 |
| 04:34 | 7 | - | 0 | - | 71 % | knocked down after 25 seconds (71 % to 54 %), attacker not in the picture; walked away in 20 s |
| 04:37 | 75 | 15.0 | 6 | 10 % | 99 % | healed at a statue, new area 14, turned away from bars 32 times, no hit |
| 04:42 | 54 | 11.4 | 5 | 10 % | 99 % | jumped by herself, but back to Springvale (area 10); turned away from bars 33 times, no hit |
| 04:48 | 0 | 0.0 | 8 | 14 % | 97 % | Springvale again; then the PC jumped to the statue at Windrise (area 15) |
| 04:57 | 86 | 17.2 | 5 | 8 % | 95 % | Windrise (area 15), best run of the night; turned away from bars 28 times, no hit |
| 05:03 | 17 | 7.8 | 4 | 15 % | 95 % | attacked, 30 s of walking away did not help, jumped away at 80 % (area 16) |
| 05:07 | 16 | 8.0 | 5 | 18 % | 80 % | attacked again, jumped away at 72 %, to used-up Springvale |
| 05:10 | 29 | 12.7 | 6 | 11 % | 72 % | out of the rocks, to Springvale again |
| 05:14 | 0 | 0.0 | 7 | 16 % | 99 % | Springvale, 5 minutes in old ground |
| 05:21 | 52 | 11.8 | 9 | 7 % | 99 % | out of the rocks, to Springvale again (3d1e640) |
| 05:32 | 80 | 16.0 | 4 | 11 % | 98 % | d7c32b8, began with a statue; turned away from bars 51 times |
| 05:38 | 18 | 8.7 | 6 | 13 % | 77 % | out of the rocks to area 16, not to Springvale |
| 05:41 | 57 | 10.6 | 11 | 14 % | 77 % | area 16 |
| 05:47 | 0 | - | 0 | - | 77 % | only a jump, by herself to a new area (19) |
| 05:48 | 61 | 12.2 | 6 | 9 % | 77 % | area 19; no video, the disk has under 15 GB free |
| 05:53 | 9 | 4.7 | 6 | 16 % | 77 % | out of the rocks, area 19 |
| 05:56 | 39 | 7.8 | 16 | 13 % | 77 % | area 19 |
| 06:02 | 0 | - | 0 | - | 77 % | used up, no waypoint leads out: ended within seconds for a statue, as planned |
| 06:03 | 25 | 13.5 | 2 | 9 % | 77 % | after the statue; out of the rocks, to used-up area 19 |
| 06:06 | 0 | - | 0 | - | 73 % | used up, ended within seconds for a statue |
| 06:07 | 33 | 12.7 | 6 | 7 % | 73 % | after the statue; out of the rocks, area 19 again |
| 06:11 | 0 | - | 0 | - | 73 % | used up, ended within seconds for a statue |
| 06:12 | 75 | 15.0 | 8 | 6 % | 73 % | after the statue, no hit |
| 06:17 | 77 | 15.4 | 6 | 9 % | 73 % | turned away from bars 31 times, no hit |
| 06:23 | 54 | 10.5 | 8 | 9 % | 68 % | healed once on the way, jumped by herself to a new area (22) |
| 06:29 | 36 | 7.2 | 12 | 12 % | 99 % | area 22, many rocks |
| 06:35 | 0 | - | 0 | - | 99 % | used up, ended within seconds for a statue |
| 06:36 | 57 | 12.8 | 7 | 9 % | 99 % | after the statue; out of the rocks, area 22 again |
| 06:42 | 0 | - | 0 | - | 99 % | used up, ended within seconds for a statue |
| 06:42 | 40 | 10.2 | 11 | 8 % | 99 % | after the statue; jumped by herself to a new area (24) |
| 06:47 | 80 | 16.0 | 5 | 9 % | 97 % | turned away from bars 61 times, no hit |
| 06:53 | 74 | 14.8 | 6 | 5 % | 96 % | last run of the night, no hit |

**The whole night, from this table:** 91 runs, 2770 new squares, 19 runs with none. By part (runs, new squares): 23:22-01:30: 25, 855;
01:30-03:30: 23, 635; 03:30-05:30: 21, 465; 05:30-06:58: 22, 815. The bad part was used-up Springvale; the last part has the versions
that leave used-up ground (#450 to #452). Three of the four characters fell before midnight UTC, none reported after that.

What each failure changed the same night (branch `fix/teleport-out-of-rocks`, `host.py` untouched, so no new question from Windows):

- Boxed in from the start, and every run would start there again: teleport once when four tries to leave the rock fail.
- Health stayed at 54 to 60 % because healing began below 50 %: now below 70 %, above 50 % at most once a minute.
- An enemy she cannot outrun follows through several runs: after 12 seconds of being hit, teleport. It also works while swimming.
- A jump landed in a dangerous place: `--quiet-places` reads the name on the panel and jumps only to a short list.
- Calling a fallen healer opens "Use revival item": without a health bar after the call not one more key is pressed.
- 17 climbs in 2.6 minutes: six climbs within 90 seconds mean another place.
- The Statue of the Seven revives and heals everybody: the safest place to start again.
- The climbs column is the summary's `recoveries`. It can also count moments when the small map was unreadable; counted again from the pictures of each climb, both numbers were the same tonight.
- A bar in sight now means another way, before anybody notices her (`--room 1`; the rule passed in `devtools/chase`).
- Fewer than 20 new squares in 150 s: the area is used up, jump on. It fired at exactly 150 s in the 01:03 run, but the pin was wrong and nothing tried again.
- So: a pin that opens something else or is not quiet is remembered (`area.json`) and a failed jump is tried again after a minute.
- Fleeing needs no new ground: the jump goes first to a quiet place she already knows.
- A stopped heal left the healer on the field: the game takes no second switch within about a second, so key 1 is pressed twice.
- Off a rock first back the way she came: 28 % fewer climbs in 30 new pretend worlds, but **no gain live** (12 runs, 2.3 climbs a minute; 2 to 3 before). Taken out again. The pretend rocks are too kind.
- Remembering rocks in a wider circle did **not** help (40 new pretend worlds): left out.
- No quiet waypoint on the opened map is now the brake: the map only shows the country around her. A used-up area is remembered, and the next run begins with a jump; moving the map to another part of the country is still missing.
- The bar finder on real pictures (looked at one by one on the PC): 17 of 19 found, 0 of 32 wrong. Both misses were the longest bars, one cut in two by the ignored strip on the right; fixed. A new finder that was far better on made-up frames found only 12 of 19 (real bars have a gradient) and is not used.
- **The biggest loss of the night: 35 of 41 teleport tries failed.** The place check read names of the map behind the half-transparent panel ("Woods", "Windrise" beside "Starfell Lake,Mondstadt") and refused quiet places. Now only the line with the country decides; on all panels the PC kept, the new answer is right.
- The direction read from the small map was right in 28 of 28 straight walks (real numbers, second session): nothing to change there.
- "No unlocked waypoint far enough (9 on screen)": everything in reach was used up, 4 runs with 4 to 19 squares. Now a step to the known place nearest to a waypoint the map has shown before; the last way out of the rocks no longer waits a minute.
- `walking_hud` in steps.jsonl is never below 0.55, because a row is only written after the walking check has passed. Whether the "climbs" are real is open: from 48d7cde on the failed looks leave their scores (`not_walking.jsonl`) and the skill corner.
- Recording a video of every run (1080p, the graphics card's encoder, to E:) costs nearly nothing: processor 15 %, encoder 12 %, disk under 1 %, and the run with it was one of the best.
- **Few quiet places in reach is what ends the exploring, not the walking:** at Springvale most panels name only the region or Windwail Highland. Since then: "Starfell Valley" will do within 150 px of a quiet place (dbb6c6a), and with no way at all the best known area gets another look (16d5848). The real answer is a map that can be moved (needs a new helper version).
- **Why she could not leave Springvale (6 runs, 1 new square):** the program clicked nothing right of x = 940 and nothing further than 420 px, because "the panel covers it". The panel opens only after the click. Since 04a87b8 the whole map can be clicked.
- "Starfell Valley" (only the region's name) was tried once and cost 18 % health at once: out again (30f0ad5).
- **Her real map from 04:56:** all 8 clickable waypoints around Springvale are refused by name, so only a statue leads out. And 7 of 15 remembered pins there do not exist (noted when the position was off); they are now forgotten after three looks without them (17e2776). The first guess, places noted beside their waypoint, was true for one place only.
- **Fleeing chose the closest known place, also when it was used up** (twice Springvale): since d7c32b8 one with new ground left comes first, and in a used-up area without a way out the run ends at once and asks for a statue.
- **Time was up while an enemy hit her (05:37), and she stood there until the next run: 94 to 77 %.** Since 639a6b4 a run goes on until she is away, 45 s at most.
- Next, with one Yes from the owner: `--move-map` (branch `feature/move-the-map`, helper version 5) moves the big map to find waypoints further away.

## With the way eyes (2026-12-28, after the night)
The picture check "is this way closed?" passed its test on Genshin and is trusted by the explorer (`--way-eyes`).
- `explore-1228084533`: 4 min, 25 new squares = 6.2 a minute, 10 climbs, closed 43 of 180 ways, an answer took 128 ms (24 threads).
- From the Windrise statue: 5 min, 78 new = 15.6 a minute, 7 climbs, closed 71 of 570 ways. The run without them began at another statue
  and was stopped: no fair comparison yet.
- Speed on the PC by threads: 1: 78 ms, 2: 76, 4: 64, 8: 64, 24: 140. It is set to 4 now.

## Not back into the rocks (2026-12-29)
Live she jumped out of the rocks from area 48 to 49 and back again, one new square in 5 minutes. An area left by such a jump is now remembered as rocky
(`rough` in `area.json`). Order for the next jump: a new quiet place, a known one without rocks, a step towards a far new one, and only then a rocky one, the one left longest ago.
Five new squares a minute in an area take it off that list. Only names on the quiet list are used, as before. Tested in made-up maps, not live yet.
