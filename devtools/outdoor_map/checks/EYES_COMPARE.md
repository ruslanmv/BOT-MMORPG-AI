# Do eyes that see closed ways help the explorer? (pretend worlds, 2026-12-28)

`eyes_compare.py`, 10 rocky worlds (202 to 211), 2 pretend minutes each, the same worlds for all. About one way in ten is closed, as in
the Genshin test pictures. Rows: `results/eyes-compare.jsonl`.

| eyes | new squares, 10 worlds | better / worse than none | recoveries |
|---|---|---|---|
| none | 324 | | 5 |
| as good as in their test (77 % found, 4 % false) | 351 | 5 / 1 | 4 |
| the same, 0.128 s an answer | 349 | 5 / 2 | 5 |
| perfect | 344 | 3 / 1 | 5 |

**No clear help.** Nearly all of the gain is one world (+17 to +20); without it: +10, +5 and +3. Perfect eyes are not better than real ones, so better
eyes are not what is missing here.

**What this cannot say:** here she recovers about once in 4 minutes, in the live run explore-1228084533 2.5 times a minute. Rocks in the
pretend world stop her but are never climbed. So whether the eyes save climbs has to come from Genshin's own recordings:
on the picture just before each recovery, did the eyes call that way closed, and how often do they say so when no recovery follows?

## The answer from Genshin's recordings (same day, no playing)
Test areas 11, 15 and 20 only: 9 runs, 1072 pictures, 55 recoveries. A 'closed' call came in the 10 s before **51 of 55**; the first one
4.7 s before (middle value). In the last 5 s the eyes said 'closed' in 59 % of 126 pictures, otherwise in 5 % of 946.
**They warn early enough to turn.** This is the second look at the test areas, and the labels come from the same walks: an explanation,
not a new test. In those runs nobody listened to them; whether she climbs less when she does needs runs with and without, in pairs.
