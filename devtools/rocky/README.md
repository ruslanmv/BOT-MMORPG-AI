# Rocks the small map does not show

Asked for by BOT, 2026-12-28: in the night runs she climbed small rocks 11 to 17 times in 5 minutes. `bench.py` puts patches of 3 to 10 stones and ledges into the land of
`outdoor_map/pretend.py`; running against one she climbs, slowly, until "x" lets go. The real walking explorer plays 3 pretend minutes in each; only its memory of rocks (`detect.Blocked`)
is exchanged (`patches.py`). Today's memory climbs 2.9 times a minute there; live it was 1.4 to 6.5.

## Practice, worlds 11-26
| Memory | New squares a world | Climbs a minute |
|---|---|---|
| today: a wall counts within 10 pixels | 38.9 | 2.92 |
| **20 pixels** | **41.7** | 2.78 |
| patch closed for 3 minutes after two climbs within 15 pixels | 40.2 | 2.55 |
| after a climb 10 pixels back along her trail | 39.1 | 2.54 |
| both of these | 38.4 | 2.75 |

Three more forms on the first 11 of these worlds (today 37.7, 20 pixels 41.3): 30 pixels 40.4, every single stone closed 38.4, 20 pixels and every stone closed 40.8. Eight forms on the same
worlds: the winner's practice numbers are too kind.

## Rule for the test (written 2026-12-28, before worlds 101-140 were played)
20 pixels against today, 40 new worlds, once (`bench.py today,far 101 141 ...`). Pass, all of:
1. at least **3 %** more new squares, and the lower end of the 90 % range over the worlds (10,000 draws) is above zero,
2. not more climbs a minute,
3. not more runs that end in the rocks or lost.

## Result: FAILED, keep today's memory (2026-12-28, once, worlds 101-140)
20 pixels: 41.0 new squares a world, today: 41.1 (difference -0.2, 90 % range -1.7 to +1.4; better in 12 worlds, the same in 8, worse in 20). Climbs 2.99 a minute against 2.67. Points 1 and 2 do
not hold. The 7 % of the practice was luck: eight forms on 16 worlds, and the best one looked good.

What is worth more than another memory: the time each climb costs. Over these runs one climb more goes with 1.0 new squares fewer, about 3 seconds of walking; on the rock itself she spends only
0.4 s. The rest is letting go (1 s), walking away from it (1.2 s), finding the place again, and choosing. Before that is shortened, the PC has to measure how long she really
falls after "x". Numbers: `docs/rocky-results/test-1.jsonl`.

## Second question: off a rock sooner. Rule, written 2026-12-28 before the test worlds were played
Today, after letting go, she first walks "towards the nearest road", often into the next stone, and only on the fourth try back the way she came. `quick.py` holds two changes to
`drive_explore.py`:
- **back-first:** tries 1 and 4 go back the way she came, tries 2 and 3 towards the road;
- **quick:** after "x" (and after the walk off the rock) a look every 0.1 s, on after two walking looks in a row, never later than today (1.0 and 0.3 s);
- **both** together.

Practice so far (used worlds 11-18, 8 of 16 done when this was written): climbs a minute 2.66 today, 1.45 with either; new squares a world 36.5 against 41.0; seconds from the
first "x" to walking on 4.1 today, 2.9 back-first, 2.7 both. Part of the gain in squares is one world where only today's way got stuck. Practice has been too kind before (rocks, first question).

**Test, once: worlds 201-230, 3 minutes each, today, back-first and both.** A version passes when, against today:
1. at least **25 % fewer climbs** a minute,
2. **not fewer new squares**,
3. **not more** runs that end stuck in the rocks, and not more that end for another reason than the time.

If both versions pass, "both" is proposed only when its seconds from "x" to walking on are at least 0.2 shorter; else back-first alone, the smaller change.
**Made up here:** the way she came is always free, stones do not move, and she lands 0.1 to 0.9 s after "x". The game may differ: live, count climbs a minute before and after.

### Result: PASSED, both versions (2026-12-28, worlds 201-230, once; `docs/rocky-results/test-2.jsonl`)
| | Today | back-first | both |
|---|---|---|---|
| Climbs a minute | 2.47 | 1.75 (-29 %) | **1.78 (-28 %)** |
| New squares a world | 36.9 | 39.5 | **39.8** |
| Seconds from the first "x" to walking on | 4.5 | 3.0 | **2.7** |
| Runs that ended stuck in the rocks | 2 | 0 | **0** |
| Runs that ended lost | 5 | 4 | **4** |

"both" is 0.27 seconds shorter than back-first alone, so by the rule **both** is proposed: `both.patch`, against `fix/teleport-out-of-rocks` 9ab21cd.
**Sure:** fewer climbs. **Not sure:** more new squares (better in 12 worlds, worse in 10; the difference of +2.9 could also be anything from -1.2 to +7.6). The first question of this
page (keeping away from known rocks) failed its test; it stays out. All of this is the pretend world, not Genshin.

### Live: no gain, taken out again (2026-12-28)
Twelve runs with `both.patch` on the PC: 107 climbs in about 47 minutes, 2.3 a minute; before it 2 to 3. **The pretend test passed and the game disagreed**, so BOT took the change
out, as agreed beforehand. Why the pretend world was too kind: its rocks are single blocks one can walk round, and the way back is always free. In the game the climbs come in
bursts, 25 in 3 minutes at one spot: more likely wide slopes that cannot be passed on either side. Until this world has such slopes, no result from this page should go live.

## Caught in a pocket: remembering the ways tried does not help (2026-12-28, practice only, closed)
The spot of 25 climbs, as the PC measured it: 19 x 26 map pixels, climb places 0.1 to 2.6 apart, 90 and 135 degrees never tried. Two reasons were found in the code: ways off a rock are forgotten at the
next climb (BOT), and a way beside a wall counts as a wall too, while the same wall hit ten times weighs no more than once (Studio). Both were built (`quick.py ways`, `pockets.py Count`) and
tried by putting her into 40 such pockets with one way out (`trapped.py`, worlds 1-40, 150 seconds):

| | Out | Mean time (150 s if not out) | Against today, 95 % range | Climbs |
|---|---|---|---|---|
| today | 25 of 40 | 82.9 s | | 9.7 |
| walls counted | 26 | 80.7 | -4.5 to -0.2 s | 9.3 |
| ways remembered | 25 | 82.1 | -3.6 to +1.2 | 10.5 |
| both | 26 | 79.9 | -7.3 to +0.5 | 10.2 |
| both, stronger | 27 | 79.3 | -11.7 to +4.9 | 10.4 |

Two or three seconds are not worth a change, so no test was played and no patch sent. In a third of the pockets she stays until four tries have failed: there the teleport is the way out, which BOT has made
quicker (93c2502). In free walking (`pockets.py`, 24 worlds) nothing differs either. It is also still open whether that spot was a pocket at all or bushes taken for climbing (`devtools/walking_eyes/`).

# Land with climbing (2026-12-28, asked for by BOT: the owner's "avoid climbing walls without sense")
`climb_land.py`: walking into a slope makes her climb, "x" drops her to its foot, stamina ends. Slopes are wide sides of mountains, not stones, and she always starts on connected ground.
**Set to the game, not to taste:** 98 live runs from the shared messages against 24 practice lands with the same explorer (`feature/no-corner-banging` f1055cd):

| | Live | Here |
|---|---|---|
| recoveries a minute, all runs together | 1.9 | 1.7 |
| middle run | 1.7 | 2.0 |
| new squares a minute | 10 (middle run) | 14 |

And it repeats a live result: "back-first", which passed on the older land and brought nothing live, brings nothing here either (2.66 recoveries a run against 2.00).

## Practice, 32 lands with more than 20 % slopes, 90 seconds each: what she does AFTER a climb changes nothing
Recoveries a run, today 2.00: `leave_corners` off **exactly the same** (three climbs in 20 s hardly ever happen here, one recovery takes 4 s and she walks in between), back-first 2.66, slope remembered as a
half circle 2.12, goal given up after one climb 2.06, along the slope on one side 2.12. Half of her climbs are at slopes she had not met before: only eyes can help there.

## Eyes did not help either, because the explorer does not listen to them
Eyes that are told the truth (every slope within 8 map pixels, ahead and 45 degrees to either side): 2.06 as today weighs them, 1.66 with a weight of 5. Two leaks, found by asking for every climb what was going on:
1. `drive_explore.py` asks the eyes only when it chooses a way anew. **After a turn it holds the way for 3 seconds and asks nobody**, and a path ("exact") wins over the warning.
2. 32 of 49 climbs in 8 steep lands happened **while leaving a rock**: "towards the nearest road" leads into the next slope.

`heed` asks at every look, a warning on the way she walks ends the holding, and a path into a warned way is not taken. With `back` (off the rock the way she came) and a weight of 5 (`explore_live.DOUBT`):

| 32 practice lands | Recoveries | New squares | Lands with fewer / more |
|---|---|---|---|
| today | 2.00 | 23.1 | |
| perfect eyes, heed + back | **0.72** | 26.5 | 18 / 3 |
| eyes that find 80 % and call 10 % of the open ways closed, heed + back | **1.12** | 24.6 | 14 / 3 |
| the same eyes without heed | 2.00 | 23.2 | 10 / 7 |

This may be why the way eyes warned before 51 of 55 live recoveries and still won nothing in the pair of runs. Not proven.

## Rule for the test, written before lands 1101-1160 were played
`climb_land.py today,see80,heed+back+see80 1101 1161 docs/rocky-results/climb-test-1.jsonl`, all lands, flat ones too, once. `heed+back+see80` against `today`, all of:
1. at most **70 %** of the recoveries, and the 95 % range of the difference over the lands (10,000 draws) below zero,
2. at least **95 %** of the new squares,
3. not more runs that end early.

**Made up:** the eyes' mistakes are drawn for each place and way by themselves (real ones come in clusters), nothing else is in the land (no enemies), stamina and falls (they never happened, she lets go after a second).

## Result: FAILED (2026-12-28, once, 60 lands, `docs/rocky-results/climb-test-1.jsonl`)
| | today | eyes, not listened to | **eyes, heed + back** |
|---|---|---|---|
| recoveries a run | 1.77 | 1.68 | **1.57 (-11 %; at least -30 % needed)** |
| 95 % range of the difference | | -0.37 to +0.20 | **-0.63 to +0.23**: not below zero |
| new squares a run | 22.4 | 22.8 | 22.9 |
| climbs a run | 3.68 | 3.50 | 1.72 |
| ended early | 5 | 6 | 2 |

Points 2 and 3 hold, point 1 does not. Fewer in 22 lands, more in 11. The practice had promised -44 %: it was played on steep lands only, and the change had been made by looking at some of them.
**Why it failed**, seen in four of the lands where it got worse: when all three ways ahead are closed she walks straight on, because turning back costs nearly as much as a closed way; and once she has turned,
what the eyes said before is forgotten.

False alarms, practice (32 steep lands, heed + back, today 2.00): finds 60 % with 10 % false 1.44; finds 80 % with 30 % false **2.12 and fewer new squares**; with 50 % false 1.66 and fewer new squares.
So eyes that call many open ways closed are not worth switching on. Live, the way eyes called about half of all ways closed; how many of those were open is not known.

## Version 2: she remembers what the eyes said (`heed+mind+back`)
What the eyes said is kept for the place (6 map pixels) and the compass way, the newest counts, and a closed way costs 10 instead of 5: more than turning back. Practice on 48 lands taken as they come
(1201-1248, flat ones too, none looked at before): recoveries 1.88 today; 1.06 with `heed+mind+back`, 1.10 without `back`; 1.02 (without `back`) with eyes that call 30 % of the open ways closed. New squares 20.4 against 23.1 / 22.4 / 21.2.

### Rule, written before lands 1301-1400 were played
`climb_land.py today,heed+mind+back+see80x10,heed+mind+back+see80f30x10 1301 1401`, once, 100 lands as they come. For the eyes with 80 % found and 10 % false, against today, all of:
1. at most **70 %** of the recoveries, and the 95 % range of the difference (10,000 draws over the lands) below zero,
2. at least **95 %** of the new squares,
3. not more runs that end early.

The eyes with 30 % false alarms are judged by the same three points on their own: they say how good real eyes must be, they do not decide about the change.

### Result: PASSED (2026-12-28, once, 100 lands, `docs/rocky-results/climb-test-2.jsonl`)
| | today | **eyes 80 % found, 10 % false** | eyes 80 % found, 30 % false |
|---|---|---|---|
| recoveries a run | 2.37 | **0.87 (-63 %)** | 1.15 (-51 %) |
| 95 % range of the difference | | **-1.94 to -1.07** | -1.68 to -0.77 |
| fewer / more recoveries, lands | | 53 / 13 | 57 / 14 |
| new squares a run | 21.4 | **23.5 (+10 %)** | 21.0 (-2 %) |
| climbs a run | 5.42 | 0.92 | 1.35 |
| ended early | 8 | 3 | 1 |

All three points hold, for the worse eyes too. **What it does not say:** the eyes here are told the truth about the land and err by chance; the real way eyes look at pictures and can be wrong for a whole hillside.
Nothing of this was played in the game.

**The patch:** `climb.patch` (made by `climb_patch.py`, against `ultimate` with #478 in it). Without approved eyes (`eyes.checked`) nothing changes: six lands, row for row the same. The way off a rock she came waits for
approved eyes, too: without eyes it was worse than today.
**Before it counts live:** (1) 50 ways the way eyes called closed and 50 they called open, looked at by a person: at least 40 of the closed ones really closed and 40 of the open ones really open;
(2) milliseconds of one look of the eyes on the PC, as they are asked at every look now; (3) pairs of runs with and without, `night/way_eyes_pairs.py`.

**One test of `test_outdoor_drive.py` fails with the patch**, `test_doubt_about_a_way_prefers_another_one_but_never_forbids`: with every other way "stuck" at 9.0 it wants the doubted way, and a doubt costs 10 now.
She still never forbids a way (with "stuck" at 12 she takes it). BOT decides: keep 10, the tested number, and set the test to 12, or take 5, which was as good in practice (0.96 against 1.10 recoveries) but was not in the final test.

## Only the way straight ahead: is that enough?
A person can check in a picture only the way straight ahead (`outdoor_obstacles/looked_at.py`), but the passed test let all three ways steer. **Rule, written 2026-12-28 before any run of it**, on `ultimate`
bdcbbd0 (with BOT's two additions): one test on lands 1701-1800, never looked at, eyes 80 % found and 10 % false: today, all three ways, only straight ahead (what they say is remembered for place and compass way as before).
Straight ahead passes when all hold:
1. at least half of the fewer recoveries that all three ways bring, and the 95 % range of straight - today lies below 0;
2. not fewer new squares a run than today;
3. not more runs that end early than today.
Practice before: lands 1511-1534.

### Practice (2026-12-28): not enough, the test was not started
64 lands (1511-1534 new, 1301-1340 from the test above), `docs/rocky-results/straight-ahead-practice.jsonl`:

| a run | today | all three ways | only straight ahead |
|---|---|---|---|
| recoveries | 2.11 | 1.00 | 1.67 (straight - today: -1.08 to 0.23) |
| climbs | 4.70 | 1.09 | 1.92 |
| new squares | 23.0 | 22.9 | 23.0 |

Straight ahead alone keeps about **40 % of the fewer recoveries** (half is asked) and 77 % of the fewer climbs; no new ground is lost. Lands 1701-1800 stay unused.
On lands 1301-1340 `ultimate` bdcbbd0 gives the same three averages as the version of the test, today and with eyes: BOT's two additions change nothing there. Lands 1511-1534 are easier: all three ways brought 1.54 -> 1.00 there, and
2 new squares fewer (24 lands only).
**What it needs: the sides checked as well.** `outdoor_obstacles/looked_at.py pick --sides` does that with moments where she turned by 45 degrees on the spot. Both checks passed = all three ways may steer.

## How good must the eyes be? (practice, 2026-12-28 night, lands 1559-1582, 90 s, `docs/rocky-results/how-good-eyes-practice.jsonl`)
Where the rest comes from, on 24 other lands (1535-1558): without eyes 68 recoveries, 27 needed more than one try, and 49 more climbs happened while she was leaving a rock. With eyes (80 % found, 10 % false) 26 recoveries, **every one on the first try**, 4 of 26 within
12 s of the one before. So the way off a rock is no longer what costs; the slopes the eyes do not see are.

| eyes: slopes found / open called closed | recoveries a run (95 % range of the difference to today) | new squares |
|---|---|---|
| none (today) | 1.83 | 24.7 |
| 40 % / 10 % | 1.62 (-0.88 to +0.42) | 24.3 |
| 60 % / 10 % | 1.04 (-1.42 to -0.21) | 25.3 |
| 80 % / 10 % | 0.71 (-2.00 to -0.33) | 24.1 |
| 90 % / 10 % | 0.42 (-2.17 to -0.75) | 24.4 |
| 100 % / 0 % | 0.08 (-2.58 to -1.00) | 26.8 |
| 60 % / 10 %, wrong for whole hillsides | 0.67 (-1.96 to -0.46) | 24.0 |
| 80 % / 10 %, wrong for whole hillsides | 0.25 (-2.38 to -0.92) | 24.5 |

- Eyes that find fewer than about 60 % are hardly worth it. Mistakes for a whole hillside (40 pixels) do no more harm than mistakes by chance. A first run of those two rows drew the same mistakes on every land; thrown away and run again.
- "wide" (a climbed slope is remembered as wide) brings nothing on top: 0.54, 0.71 and 0.25. No final test was started.
- **The real eyes, straight ahead, from the 100 marked pictures** (closed right 44 of 50, open right 49 of 50): how many closed ways they find depends on how often they say "closed". At 20 %: 87 % found (70 to 97 %), 3 % false; at 48 % (as in the counted
  pair): 96 % found, 11 % false. That would be as good as the best rows above. **It does not explain the lost pair** (21 climbs against 6): that one was played before the repair, and the sides have not been checked. Only pictures that could be judged count here (9 could not).

## A short look left and right (2026-12-28, night)
**Why:** on the PC 188 of 480 recoveries came less than 8 s after the one before (`wall_incidents/README.md`); in this land without eyes 29 of 68. With eyes that see to three sides these chains are nearly gone, but only "straight ahead" has passed
its check with pictures. So she looks straight ahead three times: when the eyes warn on her way and she does not know the ways 45 degrees left and right of it at this place (6 pixels), she stands, turns the camera 45 degrees one way and 90 the other, asks the eyes
about straight ahead each time (about 0.7 s), remembers it, and then chooses. `glance` in `climb_land.py`.

Practice, 40 lands (1583-1598 and 1401-1424), eyes 80 % found and 10 % false (`docs/rocky-results/look-round-practice.jsonl`): recoveries a run today 1.80, straight ahead alone 0.90, all three ways 0.87, **straight ahead with the short look 0.60**; new squares 22.7, 23.7, 23.3, 23.9.
Once round in eight steps (2.5 s) was tried first on 16 lands: after a rock only, nothing more (1.38 against 1.44); at every warning 0.94, but 13 % less new ground than without it.

**The test, written before any of its lands was opened:** lands 1701-1800, once, 90 s, the same eyes: today, straight ahead alone, with the short look, all three ways. Passed when all hold for the short look:
1. at least 50 % fewer recoveries than today, and the 95 % range of the difference lies below 0;
2. fewer recoveries than straight ahead alone, and the 95 % range of that difference lies below 0;
3. at least 95 % of today's new squares;
4. at most 3 more runs that end early than today.

Passing means: worth offering to the explorer, switched off. It approves no eyes: whether straight ahead alone may steer is the owner's decision.
**Made up:** the camera turns exactly and at once, eyes err by chance, no enemies come while she looks.

**Played once, 2026-12-28 23:00 UTC: not passed** (`docs/rocky-results/look-test-1.jsonl`, code 180660c). 100 lands, 95 % ranges:

| | recoveries a run | new squares | ended early |
|---|---|---|---|
| today | 2.18 | 21.9 | 10 |
| straight ahead alone | 0.99 (-1.61 to -0.76) | 23.4 (+0.1 to +3.0) | 4 |
| straight ahead with the short look | 0.87 (-1.74 to -0.91) | 21.9 (-1.3 to +1.4) | 3 |
| all three ways | 0.86 (-1.75 to -0.91) | 24.0 (+1.0 to +3.4) | 2 |

Points 1, 3 and 4 hold (60 % fewer than today). **Point 2 does not:** -0.12 against straight ahead alone, range -0.37 to +0.11, and it costs 1.5 squares (-2.6 to -0.4). The 40 practice lands had promised a third fewer; that was luck. The short look is not offered.
**Beside the rule:** straight ahead alone brings here 90 % of the fewer recoveries that all three ways bring (55 % fewer than today), and no less new ground. On 64 practice lands it had been about 40 %. This was not a question of this test, so it is a hint for the owner's decision,
not a pass. Lands 1701-1800 are used up.

### Straight ahead alone with worse eyes (practice, 40 lands 1425-1464, `docs/rocky-results/worse-eyes-practice.jsonl`)
| found / false | recoveries a run (95 % range against today's 2.52) | new squares (today 21.5) |
|---|---|---|
| 80 / 10 % | 1.02 (-2.20 to -0.85) | 23.3 |
| 80 / 30 % | 1.12 (-2.23 to -0.65) | 20.6 |
| 80 / 10 %, wrong for whole hillsides | 1.43 (-2.02 to -0.15) | 21.5 |
| 60 / 10 % | 1.80 (-1.35 to -0.15) | 23.2 |
| 60 / 30 % | 1.98 (-1.43 to +0.25) | 19.7 |

Missed slopes cost recoveries, false alarms cost new ground. The approved net had 78 % found and 7 % false straight ahead in its second Luanti test (`outdoor_obstacles/advice.py`).
