# Finding the way back after a fight (2026-12-27)

**Short version:** two rounds, each on new made-up areas, each run once. After the gaps in the map were closed, `temporary` found the way in 37 of 40
long fights (32 of 40 before) and wrote no false road. **Not a Genshin result.** Round 2 is at the end.

# Round 1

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

# Round 2: the map without gaps
Areas 9201-9210 and 9301-9305, never opened before, run once with `devtools/outdoor_map/frozen.json`. Only the mapper changed; the rule was
written before (`protocol.md`, "Round 2"). Files: `round2/`.

| 40 trials, gates 1-4 | freeze | continuous | **temporary** |
|---|---|---|---|
| right way back, solvable trials | 15 of 20 | 20 of 20 | **20 of 20** |
| silent when nobody can know | 10 of 10 | 10 of 10 | **10 of 10** |
| false roads written into the map | 0 | 957, in 37 of 40 trials | **0** |
| confident wrong advice | 0 | 0 | **0** |

| Long fights | freeze | continuous (false roads) | **temporary (false roads)** |
|---|---|---|---|
| 1 minute | 5 of 10 | 10 of 10 (196) | **10 of 10 (0)** |
| 2 minutes | 5 of 10 | 10 of 10 (352) | **10 of 10 (0)** |
| 4 minutes | 5 of 10 | 10 of 10 (618) | **10 of 10 (0)** |
| 8 minutes | 5 of 10 | 6 of 10 (1122), once confidently wrong | **7 of 10 (0)** |

**Gates:** 1, 2, 3 and 5 passed (no trial ended with "no walked way"; scored by `score.py --sweep` from the saved answers, `round2/sweep/results.json`). **Gate 4 failed again:** `continuous` finds the way as often in the 40 trials.
We still don't claim that the extra tracking finds more ways; it keeps the map clean.

**The three failures of `temporary`:** all after 8 minutes at a place with a double, in mist. It said "could be two places" and stayed silent.
Nothing was done about that in this round. **32 to 37 is on different areas**, so part of the difference can be the areas.
**Next:** tracking in very long fights, then real recordings on the owner's PC (they stay there). All these areas are opened now.
