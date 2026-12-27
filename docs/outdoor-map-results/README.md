# Finding the way back after a fight: the one-time final (2026-12-27)

Made-up areas 9001-9010, 40 trials, run once with the code and numbers in `devtools/outdoor_map/frozen-1.json`. **Not a Genshin result**: no
picture of the game was used. Rule: `devtools/outdoor_map/protocol.md`.

| | freeze (forget the fight) | continuous (write everything) | **temporary (track apart, check, then use)** |
|---|---|---|---|
| right way back, solvable trials | 15 of 20 | 20 of 20 | **20 of 20** |
| fights of 90 s or more | 11 of 16 | 16 of 16 | **16 of 16** |
| silent when nobody can know | 10 of 10 | 10 of 10 | **10 of 10** |
| false roads written into the map | 0 | 918, in 36 of 40 trials | **0** |
| confident wrong advice | 0 | 0 | **0** |

**Gates:** 1, 2 and 3 passed. **Gate 4 failed:** "the extra tracking helps" needed 4 more right answers than the better simple strategy, and
`continuous` found the way just as often. We don't claim it. What `temporary` adds is a clean map: `continuous` wrote false roads in 36 of 40 trials.

**Where `freeze` failed:** all five fights that ended at a place with a double on the map, in mist. It stayed silent there; it did not guess.

**Known limit:** the map joins only roads somebody walked between, so a way can be a little too long (seen once in practice, not here).
Next: the same test on real recordings on the owner's PC; those pictures stay there.

## Longer and longer fights (areas 9101-9105, run once, no gate)
Ten trials per length: five end on another road, five at a place with a double, in mist.

| Fight | freeze | continuous (false roads) | **temporary (false roads)** |
|---|---|---|---|
| 1 minute | 5 of 10 | 8 of 10 (195) | **8 of 10 (0)** |
| 2 minutes | 4 of 10 | 8 of 10 (337) | **9 of 10 (0)** |
| 4 minutes | 4 of 10 | 9 of 10 (575) | **9 of 10 (0)** |
| 8 minutes | 4 of 10 | 6 of 10 (979) | **6 of 10 (0)** |

**32 of 40 for `temporary`, weaker than the 20 of 20 above.** Its eight failures:
- **4 times "no walked way to the goal"**, all in area 9103. The place was known, but the map has a gap there. Not a matter of fight length.
- **3 times "could be two places"**, all after 8 minutes at a double in mist. Over such a time it loses track; it stayed silent, it did not guess.
- **1 time a wrong way** (area 9104, 1 minute): right place, but the advised way was too long. The only confident wrong advice in all 80 trials.

**What to improve next:** first the gaps in the map (4 of the 8, and perhaps the wrong way too: not checked), then the tracking in very long fights. These areas are opened now: a new
version needs new areas.
