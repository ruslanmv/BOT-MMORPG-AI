# When to leave an area, so that the whole night brings most new squares

Asked for by the BOT session, 2026-12-28. Today: leave when fewer than 20 new squares came in the last 150 seconds (8 a minute), or none for 90 seconds; a jump costs 25 seconds.

`walk.py`: the real explorer in closed-in areas of very different size, 20 minutes each, only the times of the new squares are kept. `rules.py`: every leaving rule cuts the same logs.
`real.py`: the PC's night (43 runs, numbers only) in the same form. `after.py`: what comes after a poor spell.

## What practice and the real night say
**1. A poor area seldom gets good again, in both.** Squares a minute in the 3 minutes after a window of 150 seconds, against a fresh area's first 5 minutes with the jump counted:

| The last 150 s brought | Practice | Real night |
|---|---|---|
| under 1 a minute | 3.0 | 1.7 |
| 1 to 4 | 4.2 | 4.8 |
| 4 to 8 | 6.6 | 7.6 |
| 8 to 12 | 8.3 | 7.2 |
| over 12 | 12.6 | 9.2 |
| **a fresh area, jump counted** | **11.8** | **11.9** |

**2. Leaving somewhat earlier is better.** 26 practice areas and the 7 fresh areas of the real night (few, and cut where the night cut them):

| Rule (all with "none for 90 s") | Practice | Jumps an hour | Real | Real, a jump 100 s |
|---|---|---|---|---|
| 150 s, 8 a minute (today) | 11.9 | 8.9 | 11.0 | 9.0 |
| **150 s, 10 a minute** | **12.5** | 10.4 | **11.8** | **9.5** |
| 120 s, 10 | 12.6 | 12.2 | 11.5 | |
| 150 s, 12 | 12.6 | 14.0 | 11.6 | |
| 60 s, 8 | 12.3 | 16.7 | 12.4 | 9.1 |
| below half of the area's best | 11.6-12.2 | 8-11 | 11.0-11.2 | |
| never | 9.8 | 5.6 | 8.2 | |

**3. The night lost far more by jumps that failed: 35 of 41 tries.** Never leaving is what a failed jump amounts to, and that costs about a quarter. The last area got 25 minutes and 17 failed tries at 3 squares a minute.
(BOT has found why: names on the map shone through the panel.)

**Coming back to a half explored area** is the same walk going on: 5 to 8 a minute. Worth it only when no fresh area is left.

## The rule, written before the new areas are walked (2026-12-28)
Areas 1301-1360, 20 minutes each, once. Today's rule against "150 s, 10 a minute" (`USED_UP` 20 -> 25, nothing else), 6-hour nights, a jump 25 s. The new number goes to BOT if
1. it brings more squares a minute, and the 95 % range (areas drawn anew) lies above 0,
2. with a jump of 100 s it is still not worse,
3. it makes at most 3 more jumps an hour: every jump is a risk (one cost three characters on the first night).
Otherwise today's stays.

## When there are only so many areas to go to (practice, 40 areas, nights of 2 hours; `rules.py --areas N --hours 2`)
On 2026-12-28 four live runs had no unlocked waypoint in reach. Then every jump goes back to a place already walked in part.

| Areas to go to, an hour | Today, 8 a minute | 10 a minute | None for 90 s only |
|---|---|---|---|
| 7 or 8 | 11.2 | 11.1 | 10.9 |
| 12 or 13 | 12.3 | **12.7** | 11.2 |
| 20 | 12.1 | **12.7** | 11.1 |

So leaving earlier pays only while there are about 11 or more places an hour to jump to; with fewer it changes nothing, but makes more jumps. **More places to go to (unlocked waypoints in reach) are worth as much as the rule.**

### Decision for now: it stays at 8 (2026-12-28, before the test on new areas was finished)
The real number is about 10 areas in the first 4 hours, 2 to 3 an hour, far below 11. There all rules bring the same (5 areas in 1 hour, practice: 9.2 to 9.3 a minute for 10, 8, 6 and 4 a minute and for "none for 90 s"),
only the jumps differ: 13.9 an hour with 10 a minute, 11.4 today, **6.6 with "none for 90 s" alone**. A jump is a risk, so while no fresh place is in reach the safest rule is to jump only when nothing at all came for 90 seconds.
The test on 60 new areas goes on; it can only answer what is best with plenty of places to go to.

## The test (2026-12-28, areas 1301-1360, once): failed, today's 8 a minute stays
| | Squares a minute | Against today, 95 % range | Jumps an hour | With a jump of 100 s |
|---|---|---|---|---|
| **today, 8 a minute** | 12.06 | | 8.5 | **10.26** |
| 10 a minute | 12.24 | +0.18 (-0.52 to +0.66) | 11.3 | 9.91 (-0.35, -1.17 to +0.26) |

Point 1 fails (0 lies inside the range), point 2 fails (worse with slow jumps), only point 3 holds (2.8 more jumps an hour). The gain of the practice areas (+0.55) and of the few real logs was chance or special
to them. So today's rule stays also with plenty of places to go to, and the statement above that 10 pays from about 11 places an hour is not confirmed.
