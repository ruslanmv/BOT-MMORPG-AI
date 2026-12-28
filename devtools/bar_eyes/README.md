# Seeing near and half covered health bars

Owner: the AI Video Studio session, asked for by BOT on 2026-12-28 after a live run: three enemies stood around the team and `healthbar.find` saw no bar. **Made-up frames only,
no picture of Genshin was used.** The finder is off until the PC has tried it on its own pictures.

**Why today's finder misses them.** At 1080p it believes nothing longer than 135 or higher than 10 pixels; near bars are bigger. And red behind a bar (fire, cloth, petals) melts
with it into one blob that is thrown away. **What `bars.py` does:** red that is higher than any bar is cut away column by column; what is left must be one flat colour, level to the
pixel, with full corners, and with nothing of the same red just above or below; pieces of one bar on both sides of a trunk are put together. Length hardly matters any more.
The answer has the same form as `healthbar.find`, so it can take its place.

| File | What |
|---|---|
| `frames.py` | made-up 1080p pictures: bars 28 to 260 pixels long, 4 to 20 high, some half empty, some covered; fire, cloth, petals, ropes, red numbers |
| `bars.py` | the finder |
| `bench.py` | today's finder against it |

## Rule, written 2026-12-28 before the test
**Test, once:** frames 5001-5600 with bars and as many without, and 201 real pictures of TORCS, FlightGear, Luanti and MetaDrive, which have no such bar and were not looked at with
this finder. 1080p. "Found" means the box points at the bar and holds at least 40 % of the red that shows. "Near": longer than 135 or higher than 10 pixels.

**Pass, all of them:**
1. near bars: at least **85 %** found when free, **65 %** when partly covered;
2. far bars: at least **80 %** when free, and in no group worse than today's finder;
3. a wrong bar in at most **2 %** of the pictures, in each of the three kinds;
4. at most **40 ms** a picture on one core (95 of 100).

Practice (frames 1001-1300, used for choosing): near 96 / 81 %, far 90 / 85 %, wrong 1.0 / 0 / 0 %, 27 ms; today's: near 0 / 0 %, far 52 / 19 %. Made smaller to 720p: near 96 / 78 %, far
87 / 69 %, but wrong bars in 4 % and 2 %: so give it the full picture.

**After a pass, on the PC, before it is switched on:** its own 50 pictures with a bar and 50 without, `healthbar.py check` with this finder, 80 % and 2 % as always. What can be
different there: the true colour of the bars, a frame or shine on them, red things nobody thought of.

## Result: PASSED (2026-12-28, once; `docs/bar-eyes-results/test-1.json`)
| | Needed | Today's finder | **New finder** |
|---|---|---|---|
| Near bars, free (276) | 85 % | 0 % | **95 %** |
| Near bars, partly covered (129) | 65 % | 0 % | **90 %** |
| Far bars, free (512) | 80 % | 55 % | **89 %** |
| Far bars, partly covered (184) | not worse than today | 19 % | **75 %** |
| Pictures with a wrong bar: frames with bars / empty / other games | 2 % each | 1.2 / 1.2 / 0 % | **0.3 / 0.3 / 0 %** |
| Milliseconds a picture (95 of 100) | 40 | 23 | **28** |

Today's 0 % for near bars follows from its limits; the frames were made with exactly such bars, so this is no measure of how often it fails in the game.
**Next: the PC's own check**, `bar_check.py` (numbers only leave the PC). Until it passes there, `healthbar.find` stays.

**Two corrections, learned after the test:** BOT had meanwhile let `healthbar.find` see long level bars of near enemies (51cbb9d, measured live: 131 x 8 at 720p). On the practice
frames 1001-1250 that version finds 23 % of the near free bars and 7 % of the covered ones, against 95 and 81 % here, so the new finder is still worth it, but "0 %" is history.
And the PC's saved pictures are 1280 x 720. There the finder made 2 to 4 % wrong bars in practice. It now enlarges smaller pictures to 1080 rows first; full-size pictures go
through exactly as in the test above.

## Second rule, for 1280 x 720, written 2026-12-28 before its test
Frames 6001-6600 with bars and as many without, made smaller to 720p, once; the baseline is BOT's newest `healthbar.find`. The same limits as above (near 85 / 65 %, far 80 % and no
group worse than the baseline, wrong bars at most 2 % in each kind); at most **50 ms**, because of the enlarging. The 201 pictures of other games run along, but they have been used.
Practice (1001-1300): near 95 / 81 %, far 84 / 78 %, wrong 1.3 and 0.7 %, 37 ms.

### Result at 720p: PASSED (2026-12-28, once; `docs/bar-eyes-results/test-2-720p.json`)
| | Needed | BOT's newest finder | **New finder** |
|---|---|---|---|
| Near bars, free (296) / partly covered (116) | 85 / 65 % | 24 / 5 % | **93 / 93 %** |
| Far bars, free (456) / partly covered (204) | 80 % / not worse | 45 / 21 % | **87 / 72 %** |
| Pictures with a wrong bar: with bars / empty / other games | 2 % each | 1.8 / 2.5 / 0 % | **1.0 / 0.5 / 0 %** |
| Milliseconds a picture (95 of 100) | 50 | 9 | **35** |

**Faint bars: no safe rule.** Looked at afterwards, 40 bars of each kind on plain land, 720p. Small solid ones are found now, really faint ones are not:

| Size, how solid | BOT's | New | | Size, how solid | BOT's | New |
|---|---|---|---|---|---|---|
| 39 x 6, 100 % | 90 % | 98 % | | 12 x 4, 100 % | 0 % | 85 % |
| 39 x 6, 65 % | **80 %** | 48 % | | 12 x 4, 65 % | 0 % | 48 % |
| 39 x 6, 50 % | **42 %** | 8 % | | 12 x 4, 50 % | 0 % | 2 % |

For half-faded bars of middle size BOT's finder is the better one. Using both together was not tested; their wrong bars would add up.

## On real pictures: worse than today's finder, not used (2026-12-28)
The PC looked at its own 1920x1080 pictures: 19 with a sure bar, 32 calm ones with fire, red cloth, flowers and ground markers.

| | Bars found | Wrong bars |
|---|---|---|
| `healthbar.find` (today) | **17 of 19** | 0 of 32 |
| `bar_eyes` | 12 of 19 | 0 of 32 |

**Both made-up tests passed and the game disagreed.** The likely reason, measured by the PC on two bars: real bars are not one flat colour. They are darker at both ends (brightness 161-166 left,
244-252 in the middle, 140-149 right) and at the top, and have no dark frame; `flat = 9` and `least_light = 200` throw such bars away. The made-up bars were flat because nobody here had seen a real one.
There is no second try: today's finder is already better on real pictures and BOT has fixed its two misses. The lesson for the next detector: ask for the measured colours of a few real ones **before** drawing made-up ones.
