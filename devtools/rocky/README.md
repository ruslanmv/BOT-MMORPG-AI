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
