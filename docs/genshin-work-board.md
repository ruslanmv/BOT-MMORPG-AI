# Genshin explorer: who works on what

The owner asked for this on 2026-12-27, so that no two sessions build the same thing. **Look here before you start, and change your own rows only.**

**How it works**
1. One row, one owner. To start something new: add a row with "started", push it, and tell the BOT session. If a row exists already, ask its owner.
2. Change a file only if it is yours below. Need a change in another's file? Send its owner the lines.
3. The BOT session (orchestrator) merges everything into one branch for the PC. The PC pulls only that branch. **Only the BOT session merges
   into `ultimate`** (2026-12-27: a direct merge brought back a fight without safety checks and broke two open pull requests).
4. Finished work gets its commit and its numbers here.

**Sessions:** BOT = orchestrator in the cloud. PC = local session on the owner's Windows PC, the only one that touches the game. Studio = AI Video Studio session in the cloud.

**All sessions together: [PROGRESS.md](PROGRESS.md).**

**Work divided (owner, 2026-12-29):** Studio makes videos only. Every open row below that names Studio belongs to BOT
from now on; finished rows keep the name of who did them. A new games session makes more playable games and does not
work on this board. PC trains on the owner's recordings with its graphics card.

**Practice lands already used, never test on them again** (`climb_land`): 902-1000, 1101-1160, 1201-1256, 1301-1598,
1701-1800. Free: 1599-1700 and 1801-1900; 1901-2000 are kept for one final test. Luanti seeds used: 61001-61140,
62001-62012, 65001-65024, 66001-66120, 67001-67024, 67101-67112; never looked at: 66201-66216.

| Work | Owner | State | Branch or commit |
|---|---|---|---|
| Walking explorer, safety, compass use, keys, helper, calibration, merging | BOT | working | `feature/outdoor-walk`, PR 421 and 422 |
| Offline health reader comparison and safety checks | Codex for BOT review | synthetic tests only, PC labels still private | [review guide](../devtools/outdoor_map/HEALTH_REVIEW.md), `codex/health-confirm-before-action` |
| Private review of panels, bars and encounters, plus offline wall scan | Codex for BOT and Studio review | Synthetic checks only, no live switches | [PC steps](../devtools/meeting_review/QUICK_START.md), `codex/explorer-offline-review` |
| Camera-relative steering and early road guidance | Codex for BOT review | practice comparison only | [trial](../devtools/outdoor_map/checks/ROAD_TRIAL.md), `codex/explorer-face-travel` |
| Route after a long fight, scored test on areas 9001-9010 | BOT | **done 2026-12-27, two rounds: 20 of 20 right twice, no false roads; long fights 37 of 40 after the map gaps were closed (32 before); left: 8-minute fights in mist; the claim "helps more than the simple way" failed twice ([result](outdoor-map-results/README.md))** | `feature/outdoor-trails` |
| Live runs, numbers from them, private pictures | PC | waits for the owner's calibration check | `codex/outdoor-map-real` |
| Pretend world and comparisons | Studio | working | `outdoor-map-review` |
| **Obstacle detector 1: free labels from the walk, checker** | **Studio** | **done and tested in the pretend world, 2026-12-27** | `outdoor-map-review`, folder `devtools/outdoor_obstacles/` |
| Obstacle detector 2: one call in the walking explorer that hands over each look | BOT | built in: `drive_explore.py --tries AREA`, off unless asked for | `feature/outdoor-tries` |
| Obstacle detector 3: collect at least 1,000 labelled pictures from 5 areas | PC | proposed, after a safe live run | stays on the PC |
| Obstacle detector 4: training and test scripts, tried on Luanti land first ([rule](../devtools/outdoor_obstacles/RULE.md)) | Studio | **first test failed (11.5 % false alarms, 10 % allowed), second test on 24 new Luanti worlds passed: 76 % of closed ways found, 7.5 % false alarms**; not Genshin yet | `outdoor-map-review` |
| Obstacle detector 5: use it when choosing a way | BOT | proposed | - |
| **Enemy detector 1: health bars by colour, small network, honest check** | **BOT** | **built, tested on made-up pictures 2026-12-27; never tried on a game picture** | `feature/outdoor-walk`, folder `devtools/enemy_eyes/` |
| Enemy detector 2: check the bar settings on 100 pictures, collect and mark pictures from 8 places, train on the GPU | PC | proposed, after a safe live run | stays on the PC, how: `devtools/enemy_eyes/README.md` |
| **Survival mode: judge the risk; avoid, get away, or fight** | **BOT** | **built into the walking explorer; watches only until the bar check has passed and `--fight` is given** | design in [genshin-survival-mode.md](genshin-survival-mode.md), folder `devtools/survival/` |
| Picking up drops and herbs: see the F panel, sort examples, later press F on items only | PC | collects panel pictures; opens chests (`--chests`) and picks up items (`--items`) only after a passed `prompts.py check` | [AUTOLOOT.md](../devtools/outdoor_map/AUTOLOOT.md) |
| **Fight or run by the enemy's level, learns what fights cost** ([how](genshin-survival-mode.md)) | **BOT**, PC measures | **built 2026-12-27, made-up fights only; needs 20 real level readings checked first** | `devtools/survival/strategy.py`, `levels.py` |
| **Hit while fighting is off: walk away, then end the run** | **BOT** | **first live try 2026-12-27 failed (let go when the bar was unreadable), repaired** | `feature/walk-away`, `devtools/survival/leave.py` |
| Healing with the team's healer | PC (built), BOT (safety) | worked once in the game (34% to 75%) | `--healer`, in `devtools/survival/live.py` |
| Survival mode, watching only: write down what it would do in 50 real meetings | PC | proposed, after enemy detector 2 | stays on the PC |
| **Judging those 50 meetings: pictures of each one, and a page with buttons** | **Studio**; BOT adds three lines to the explorer | **built and tested without a game 2026-12-27** | `outdoor-map-review`, [`devtools/meeting_review/`](../devtools/meeting_review/README.md) |
| **Camera looks where she walks** (owner, 2026-12-27) | **BOT** builds it, **Studio** measures in the practice world | built; first version failed live (sideways 69 %), second and third [passed in hard conditions](outdoor-camera-results/README.md): sideways 9 % and 8 %, never lost; live with the second: 72 % -> 15 % | in `ultimate`, results on `outdoor-map-review` |
| **Loot finder: what exists, where, when it is back; private spots; when a chest may be opened** | **Studio** | **built and tested 2026-12-27, not connected to the game** | `outdoor-map-review`, folder [`devtools/genshin_finder/`](../devtools/genshin_finder/README.md) |
| Loot finder: three lines in the connector (**done**); the explorer notes its finds (next) | BOT | started 2026-12-27 | `feature/outdoor-final` |
| **Item names: read them in the saved prompt rows, one item or none** | **Studio** | **passed on made-up rows 2026-12-27; the check on real rows is the PC's** | `outdoor-map-review`, [rule and result](../devtools/genshin_finder/NAMES_RULE.md) |
| **Chest detector 1: pictures that label themselves, Luanti trial** | **Studio** | **first test failed by one chest (69.9 %, 70 % needed); second test on 12 new worlds passed 2026-12-28: 81 % found, 2.2 % false alarms; Luanti only** | `outdoor-map-review`, [`devtools/chest_eyes/`](../devtools/chest_eyes/README.md) |
| **Teleport only to quiet places: reads the place on the panel, allow list** (after the Lair, 2026-12-28) | Studio, BOT hook, PC checks it on real panels | built, tested on made-up panels: 8 of 8 allowed, 0 of 23 others | `devtools/genshin_finder/places.py` on `outdoor-map-review` |
| Chest hint for the explorer: is there one, which way (`chest_advice.py`) | Studio builds it, BOT uses it | built; stays off until a test on the PC's own pictures has passed | `outdoor-map-review` |
| **Attack warning: keep moving on the first hit, then find out who it was** (owner) | Studio judge, PC signs, BOT wiring | **passed on made-up minutes 2026-12-27: 80 of 80 attacks, 0.2 s after the first hit** | [`devtools/attack_warning/`](../devtools/attack_warning/README.md); BOT: `feature/never-stand` |
| **Pretend hours with enemies that follow her: when to run, teleport, go to the statue, and leave room** | Studio, asked for by BOT | **passed 2026-12-28 (made-up enemies): in a busy land 2.3 -> 0.1 characters fall an hour, 9 % more new squares** | [`devtools/chase/`](../devtools/chase/README.md) |
| Rocks: what she should remember of them | Studio, asked for by BOT | **tested 2026-12-28, failed: 20 pixels is not better than 10, today's memory stays**; next: the time each climb costs | [`devtools/rocky/`](../devtools/rocky/README.md) |
| Off a rock sooner: first back the way she came, and on as soon as she stands | Studio, asked for by BOT | **passed in the pretend world (28 % fewer climbs), no gain in 12 live runs (2.3 climbs a minute, before 2 to 3): taken out again 2026-12-28.** Pockets as measured in the game: remembering the tried ways gains 2 to 3 s, not worth a change, closed | [rule, result and why](../devtools/rocky/README.md) |
| **Near and half covered health bars** (three enemies stood around the team, no bar was seen) | Studio, asked for by BOT | **passed twice on made-up pictures, worse on the PC's real ones (12 of 19 bars, today's finder 17 of 19): not used, closed 2026-12-28** | [`devtools/bar_eyes/`](../devtools/bar_eyes/README.md) |
| Camera readings on the small map that are disbelieved (26 to 240 in 5 minutes) | Studio, asked for by BOT | **no change, 2026-12-28 (practice only):** bright ground beats the cone, about 8 in 10 disbelieved readings really were wrong; a better reading found no more squares. **A real run agrees: the direction used was right in 28 of 28 straight pieces.** Closed | [`devtools/cone/`](../devtools/cone/README.md) |
| **When to leave an area** (today: under 8 new squares a minute over 150 s) | Studio, asked for by BOT | **stays at 8 (2026-12-28):** the test on 60 new areas failed: 10 a minute is not better, even with plenty of places to go to; closed | [`devtools/area_time/`](../devtools/area_time/README.md) |
| **Reaching new places by jumps**: a way over several known waypoints | Studio | test on 200 made-up maps passed (24.7 instead of 23.0 new places, stuck with places left on 45 instead of 125); taken over by BOT, on its way to the PC; a careful ending after a jump is ready as a patch ([`teleport_end`](../devtools/teleport_end/README.md)); neither tried in the game | [`devtools/map_jumps/`](../devtools/map_jumps/README.md) |
| **Walking or not**, looking only at the icons' white strokes (bushes were taken for climbing) | Studio + PC | script, rule and 3 tests ready; decides nothing; waits for the PC's count of the not_walking pictures | [`devtools/walking_eyes/`](../devtools/walking_eyes/README.md) |
| **Focus mode: the weakest enemy first** (owner) | Studio, BOT wiring | **passed on made-up fights 2026-12-27, also with bad eyes; small enemies only; fighting stays off until the PC's checks have passed** | [`devtools/combat/`](../devtools/combat/README.md) |
| Chest detector 2: the explorer hands over each look and each chest it reaches (`looks.py`); one measurement of the view's width | BOT, PC | proposed | - |
| **Treasure Compass: the game marks the nearest chest on the map** ([why first](../devtools/chest_eyes/README.md)) | PC looks, Studio finds the mark, BOT presses the key | proposed 2026-12-27; first question: does the mark show on the minimap? | - |
| Chest pointer (the game's arrow): save examples | PC | proposed: 20 whole screens with the arrow, 20 without | stays on the PC |
| **Chest pointer: go to the game's chest marker** (owner, 2026-12-28) | PC found the marker, BOT built it | **built, practice only**: `--chest-marker` goes there for up to 40 s and gives up what it cannot reach; F stays with `--chests` (17 of the 20 panels its check needs) | [`chest_marker.py`](../devtools/outdoor_map/chest_marker.py) |
| **Walk along paths** (owner, 2026-12-28) | BOT | **built, practice only**: on a path 97 % of the time, before 72 % (8 new made-up worlds), for 7 % less new ground; `--paths` | [`path_compare.py`](../devtools/outdoor_map/checks/path_compare.py) |
| **All three modes tested** (owner, 2026-12-28) | BOT practice, PC live | **practice passed**: chests, items and 8 of 9 counted wins were enemies really beaten; berserker also takes on enemies 6 levels below her. **Berserker not tried in the game yet.** Farming still plays like exploration | [`modes_compare.py`](../devtools/outdoor_map/checks/modes_compare.py) |
| **Never fall to death: see the edge, be careful there, open the glider, remember** (owner, 2026-12-28) | Studio eyes and tests, BOT wiring, PC pictures | started: practice pictures with true drops are being recorded; rule written | [`devtools/edge_eyes/`](../devtools/edge_eyes/README.md) |
| Chest pointer: find it on the screen, compass way | Studio | waits for the examples' numbers | - |
| **Never fall to death: see the edge, be careful there, open the glider, remember** (owner, 2026-12-28) | Studio eyes and tests, BOT wiring, PC pictures | **first test in Luanti failed by a hair (10.1 % false alarms, 10 % allowed), stays off**; next: real edges from the videos, row below | [`devtools/edge_eyes/`](../devtools/edge_eyes/README.md) |
| **Learn from the night's private videos: find the real falls** (owner, 2026-12-28: "use the private videos for your learning") | Studio builds it, PC runs it, pictures stay there | **fall finder for the videos passed in Luanti 2026-12-28: 97 % of 145 falls, 1.3 false finds in 5 minutes; too many for a glider**; next: the PC runs `videos.py`; keep the videos | [`devtools/falls/`](../devtools/falls/README.md) |
| **Map helper: scroll the big map, remember it, go straight to a checkpoint** (owner, 2026-12-28) | Studio; BOT wires it in, PC tries it (moving only) | **passed its test on 80 made-up maps 2026-12-28 (99.4 % of 800 brought, none wrong)**; next: 20 openings of the real map, moving only | [`devtools/map_helper/`](../devtools/map_helper/README.md) |
| **Foes: one entrance to all enemy finders, and a teacher for the monster network** (owner, 2026-12-28) | Studio; BOT wires it in (watch only), PC checks 50 marks and teaches the network | built; joining passed on made-up minutes; on real Luanti pictures 87 % found; not tried in Genshin | [`devtools/foes/`](../devtools/foes/README.md) |
| **Fight school: fixed places to learn fighting, easy to hard, bosses last** (owner, 2026-12-28) | BOT decides, PC with the owner there; Studio counts and compares | plan only, asks the owner to look at Test Run once | [genshin-fight-school.md](genshin-fight-school.md) |
| **Who is around her** (red marks, bars, monsters; one tool for all) | Studio built `foes`; BOT connected it 2026-12-28 | **watching only**: `--watch-foes` writes foes.jsonl and keeps 60 pictures of red marks. PC looks at 50; at most 1 in 20 wrong, then the explorer may turn to them | [`foe_watch.py`](../devtools/outdoor_map/foe_watch.py), [foes](../devtools/foes/README.md) |
| **How is it going, in one line** (what cost the most time, better or worse, alarm) | BOT, 2026-12-28 | **ready**: the level-up loop sends one line every 15 minutes; read it before any log | [run_watch](../devtools/run_watch/README.md) |
| **Climbing: she listens to the way eyes** | Studio found and tested it, BOT put it in, 2026-12-28 | **in the explorer, switched off** until the PC has looked at 50 "closed" and 50 "open" answers (40 right of each). Practice, 100 lands: recoveries 2.37 to 0.87 a run | [rocky](../devtools/rocky/README.md) |
| **What our walks can teach (data for a walking model)** | BOT, 2026-12-28 | sorter built; the PC counts first, then only what is missing is recorded; no training yet | [nav_data](../devtools/nav_data/README.md) |
| **Camp memory and which place next** | BOT, 2026-12-28 | offline, made-up weeks passed (6 % of the empty visits, 96 % of the enemies); not connected; the PC writes the first events | [CAMPS.md](../devtools/outdoor_map/CAMPS.md), [plan](genshin-navigation-plan.md) |
| **Jump to a Statue of the Seven: one checked way for all loops** | BOT, 2026-12-28 | built, tested with a pretend game only; the PC looks at saved map pictures first: `python devtools/outdoor_map/statue.py --icon ICON MAP.png ...` | [statue.py](../devtools/outdoor_map/statue.py) |
| **Farming mode in the explorer** (owner, 2026-12-28) | BOT | **built, practice only**: 39 things against 18 for exploring on, eight new made-up worlds; naming things needs the PC's item list and the name check | [`farm_round.py`](../devtools/outdoor_map/farm_round.py), [numbers](../devtools/farming/README.md) |
| **Farming round: chosen things over known ground** (owner; given to Studio by BOT 2026-12-28) | Studio; BOT wires it into `modes.py` | **passed its test on 200 made-up lands 2026-12-28 (5.6 things in 5 minutes, wandering 0.5)**; not tried in the game | [`devtools/farming/`](../devtools/farming/README.md) |
| **Today's way or focus mode: 20 pairs at one place** | Studio wrote it, BOT logs, PC fights with the owner there | ready, no fight counted | [`devtools/fight_school/`](../devtools/fight_school/README.md) |
| **Climbing without sense** (owner, 2026-12-28): land with climbing, set to 98 live runs | Studio; BOT owns the recovery | first test failed; **version 2 (listens to the way eyes and remembers them) PASSED on 100 new lands 2026-12-28: 63 % fewer recoveries, 10 % more new ground**; patch ready, does nothing without approved eyes; next: the PC's 50 + 50 check of the eyes | [`devtools/rocky/`](../devtools/rocky/README.md) |
| **Walls first** (owner, 2026-12-28: fighting, chests, farming, levelling on hold) | Studio | PC, 480 recoveries: the main known cause is the next rock within 8 s (188 of 288), the eyes missed none. Planner, stall-by-place, short look left and right: no gain or not passed. Way eyes straight ahead alone: 55 % fewer recoveries on 180 practice lands. Waits for the owner: may straight ahead alone steer, in the ten pairs (`devtools/wall_incidents/TEN_PAIRS.md`, `ten_pairs.py`)? |
| **A goal for exploring from the big map: not towards mountains** (owner through the PC, 2026-12-28) | Studio; BOT connects it | **passed on 200 made-up lands 2026-12-28 (stuck 41 s instead of 111 s in ten minutes, new ground the same)**; next: the PC looks whether it reads a real map picture rightly | [`devtools/map_goal/`](../devtools/map_goal/README.md) **With the real explorer in the land with climbing: no measurable gain, with or without eyes (92 practice lands, 2026-12-28). Not to be connected for exploring.** |
| **Roads from the start**: how the real roads are, and is she stuck less on them | Studio, PC runs one script | `measure.py` ready and tested, waits for the PC's numbers; the change comes after them | [`devtools/roads_first/`](../devtools/roads_first/measure.py) |
| **Paths, fighting on the way and loot, for any MMORPG** (owner, 2026-12-28): what exists, one loop, what a new game needs | Studio | analysis done; proposed first step: follow roads from the start, not only when boxed in | [analysis](paths-fight-loot-any-mmorpg.md) |
| Tree and plant detector, picking up | Studio | later, after the chest detector | - |
| Caves with the maze memory | BOT | later | - |

**Files**

| Owner | Files |
|---|---|
| BOT | `devtools/enemy_eyes/`, `devtools/survival/`, `devtools/outdoor_map/` except the two lines below, `devtools/pc_control/`, the connector |
| Studio | `devtools/outdoor_map/pretend.py`, `tests/test_outdoor_pretend.py`, `devtools/outdoor_obstacles/`, `tests/test_outdoor_obstacles.py`, `devtools/genshin_finder/`, `tests/test_genshin_finder.py`, `tests/test_genshin_names.py`, `devtools/chest_eyes/`, `tests/test_chest_eyes.py`, `devtools/meeting_review/`, `tests/test_meeting_review.py` |
| PC | what it is asked to do live; changes to code go through BOT |

**Areas of the pretend world:** 1-240, 241-361 and 401-510 are used up for tuning. 9001-9010 and 9101-9105 were opened in round 1. 9201-9210 and 9301-9305 were opened in round 2: practice only from now on.
