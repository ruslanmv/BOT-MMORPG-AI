# Where to explore next: a goal from the big map

The owner, 2026-12-28 (through the PC session): "check the map and do explorations that make sense, not walk towards a mountain or wall infinitely". BOT asked the Studio session for it.
**State: made-up maps only, never tried in the game, nothing walks by it. No keys, no clicks.**

**The idea: her own steps teach her to read the map.** Where she walked shows how walkable ground is drawn; where she was stopped shows mountain, rock or water. Every square of the map is compared with both.
No colour is written down, so it should fit any game with a drawn map. Three answers per square: likely, unlikely, **like nothing I know**, and the last one is never a way.
- The goal is where the way itself shows the most new ground for the time, over squares that are all at least 70 % likely. Long light lines are taken for roads.
- "Don't know": fewer than 40 squares walked or 4 squares stopped at; nothing likely in reach; she is outside the picture.
- **A failure is a lesson:** call `failed(place)`. Without it she was stuck more than today (219 s against 121 s in ten minutes, an earlier version).

```python
fit = map_helper.fit(pairs)                                             # pairs of (saved map place, atlas place), error known
m = map_goal.from_saved(atlas_picture, state, lambda p: map_helper.there(fit, p), speed=2.0 * fit["size"])
g = m.goal(map_helper.there(fit, pos))
if g["ok"]: way = [map_helper.back(fit, p) for p in g["way"]]           # points for the route follower, in her own map
```
Ask again on arrival, after a failure, or every 2 minutes. About 0.2 s for a picture of 960 x 960. **Whatever is close by decides first:** water, cliffs, enemies and health as always.
Pins and names on the map picture are like nothing she knows, or look light: they cost some ways, never add one, except a long light border line that looks like a road. `roads=False` switches that off.

## Rule, written before lands 1001-1200 were played (2026-12-28)
`map_bench.py`: lands of 960 x 960 pixels with sea, mountains and roads, each in its own colours. 8 minutes of today's exploring, then 10 minutes with goals; "today" goes on as before. A wall costs 5 seconds. Once, both:
1. **stuck at most 60 % of today's time,**
2. new ground at least 95 % of today's.

Practice, lands 131-165, played once with the final version: stuck **50 s** against 108 s, new squares 121 against 119. Straight to the nearest unwalked piece without reading the map: 157 s and 94.
**So it does not see more, it runs into mountains less than half as often.** The version before failed the rule on lands 101-125: on 4 of them she ran up to 46 times at one spot, because she had once walked over it and
walked ground was believed for ever. A failure now always shuts the spot.
Made up: how mountains are drawn (dark, shaded, with lines), that "today" is like our explorer (a simple copy: eight ways, freest first, water seen), that a mountain is always the same kind of obstacle.

## Next, on the PC, offline
One picture of the big map (the atlas), one saved map with at least 200 places and 20 walls, four or more pairs for the fit. Then draw `read()` over the map and look: are the mountains dark and the meadows light? Only then anything else.

## The test: passed (2026-12-28, lands 1001-1200, once, numbers (`repo-archive/docs/map-goal-results/test-1.json` on Hugging Face))
| Ten minutes | today | straight, map not read | **goal from the map** |
|---|---|---|---|
| stuck | 111 s | 156 s | **41 s** (at most 67 allowed) |
| new squares | 120 | 97 | **122** (at least 114 needed) |

71 % of the 2052 goals were reached; 15 % of the questions were answered "don't know". New ground: +1.8 (95 % range -3.3 to +7.1), so no real difference. On 12 of 200 lands she was stuck longer than today.
The five worst lands are small pockets between rocks, where she never got a goal and today's way is nearly as stuck on four of them: the map cannot help there, that is a case for a jump to a waypoint.

## Together with the way eyes: does the goal still help?
`goal_and_eyes.py`: the real explorer in the land with climbing. Four minutes with eyes (80 % found, 10 % false) make her map; then three minutes from the same start, once as she is, once with her far
targets from the big map. **Rule, written 2026-12-28 while the first practice lands (1401-1424) were running, 4 of 24 seen.** One test on lands 1601-1700, never looked at. Passed when all three hold:
1. at least 10 % more new squares a run, and the 95 % range of the difference (lands drawn again 10,000 times) lies above 0;
2. at most 10 % more recoveries a run;
3. not more runs that end early.

Practice decides only whether the test is worth starting, and with which settings.

### Result: the test was NOT started, practice says no (2026-12-28)
| Practice with eyes, 3 minutes a run | lands | new squares, eyes only | eyes + goal | 95 % range | better / worse |
|---|---|---|---|---|---|
| goal always | 24 | 35.8 | +1.0 | -1.75 to 4.46 | 7 / 8 |
| goal only when she gets nowhere (few new squares in the last minute, or a recovery) | 36 | 30.2 | -1.25 | -3.17 to 0.58 | 9 / 10 |

The second row was an idea from the first 20 lands: the goal seemed to help where she had two or more recoveries. On new lands that was gone: it was chance.
**A goal from the big map adds nothing measurable when she listens to the way eyes.** Lands 1601-1700 stay unused. Not tried: runs of an hour, where all new ground near her is used up.

**Without eyes, as she runs today** (`GOAL_EYES=none GOAL_WHEN=always`, practice lands 1461-1492): new squares 34.8 -> 35.4 (range of the difference -2.56 to 4.03, 8 better, 8 worse), recoveries 5.47 -> 4.94 (-1.53 to 0.44).
Nothing measurable either. The test on top of this page passed against a **simple walker** of its own; the real explorer already remembers walls, turns to far new ground by itself and leaves less to gain.
**So: do not connect it for exploring, and the PC can skip the check of 20 mountains and 20 meadows.** What it still can do is a way to a chosen far place (a farming round, a road to a teleport); that is not tested with the real explorer.
