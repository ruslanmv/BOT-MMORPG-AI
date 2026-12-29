# Does she climb less when she listens to the way eyes? (Genshin, on the owner's PC; written 2026-12-28 before the first run)

The owner said yes to about an hour of it. `way_eyes_pairs.py` holds the order and the count.

- **6 pairs of 5-minute runs**, one with and one without `--way-eyes`, at 3 quiet statues (A, B, C), two pairs each. Who begins was
  decided by lot. Both runs of a pair start at the same statue with the same saved map, copied before the first one: what the first
  run finds, the second does not know.
- Everything else is the same: walking, meetings, healer, no teleport. No code changes between the first and the last run.
- A pair counts when both runs last 3 minutes. A pair that does not is played again, two repeats at most; early ends are listed for both.
- **The eyes stay on** when all of this is true: fewer climbs a minute in at least 5 of the 6 pairs; in all at least a quarter
  fewer; and at least 90 % of the new squares a minute. Otherwise they stay an option.
- Counted are `climbs`, not `recoveries`: those also count moments when the small map could not be read. (Changed before the first run.)
- Honest limits: 5 of 6 happens by chance about one time in nine. Three places are not the whole map.

## Places (chosen 2026-12-28 10:01 UTC, before the first pair)
A = the statue at Windrise, B and C = two waypoints in Springvale: the only quiet places in view on the big map. Limits: a trial pair
(5 climbs with, 12 without; not counted, the second run knew the first one's map) had been played at Windrise, and Springvale is well
explored, so little is new there.

## Result (2026-12-28, stopped after 5 runs): not shown to help, the eyes stay off
| pair | place | with | without | counts |
|---|---|---|---|---|
| 0 | A Windrise | 5.0 min, **21 climbs**, 42 new, closed share 0.48 | 5.0 min, **6 climbs**, 73 new | yes: lost |
| 1 | B Springvale | 2.7 min, 7 climbs, 12 new, stuck in rocks, closed share 0.64 | 5.0 min, 10 climbs, 56 new | no: too short |
| 2 | C Springvale | not played | 0.2 min, began among rocks | no |

Stopped by the command center, before the planned end: with one pair lost all five others would have to be won. That is a decision
against the eyes, not a proof that they always harm: one counted pair, and the trial pair before had gone the other way (5 against 12).

**What it teaches:** 51 of 55 climbs announced beforehand (`EYES_COMPARE.md`) did not mean fewer climbs once she listened. The pictures of
the test were taken by a walker who ignored the eyes; one who follows them comes to other places. In the test 10 % of the ways were
closed, here they called 48 % and 64 % closed. Guess, not shown: among rocks everything is called closed, she turns to ways the eyes do not
see, and back again. In the pretend world the same (`eyes_compare.py rocks`, 8 worlds) gave 10 recoveries against 5 and no fewer new
squares, so it does not show clearly there. Asked from the PC, from the saved runs: how often all three ways were closed, and which ways the climbs were on.

## The eyes may steer (owner's yes, 2026-12-29), with a guard. Rule for the practice test, written before worlds 2101-2140 were played
The owner allowed the way eyes to steer, judged by 21 recorded walks instead of a person looking at 200 pictures. But the loss above was the listening, not the seeing. So `eyes_guard.py`: an answer
does not count when all three ways are called closed, or in a place where more than 35 % of the ways are; again below 20 %.
Played in the land with climbing (`rocky/climb_land.py`; the first try in `eyes_compare.py` was stopped after 9 runs, nobody ever climbs there). Since the lost pair the explorer also got its repair
(#483: it asks at every look and remembers). Lands 1901-1924 to look at, 1941-2000 once. Eyes: good ones (`see90x10`) and `see80f50x10hill`, for which half of the good land looks closed, whole hillsides
at a time. The guard goes in when, on 1941-2000,
1. with the bad eyes and the guard she has at most as many recoveries as without eyes and at least 95 % of the new squares (a bad place does no harm);
2. with the good eyes the guard keeps at least 80 % of the saved recoveries and at least 97 % of the new squares.

Practice, lands 1901-1924: the first two ideas failed, both judged by how much is called closed.
| recoveries / new squares a minute | good eyes | bad eyes |
|---|---|---|
| no eyes | 1.37 / 15.5 | |
| listens always | **0.20** / 16.4 | 0.86 / 12.8 |
| not where over 35 % is closed, nor when all three are | 0.77 / 16.6 | 1.44 / 15.4 |
| only when besides nothing new for 6, 10, 15 s | 0.60, 0.60, 0.37 / 16.3-16.4 | 1.11, 1.05, 0.97 / 12.7-13.5 |

In rocky land much closed is often true. Third idea, another kind: **where she has walked is free**, so her own trail examines the eyes (`eyes_guard.py`). The rule and the test lands stay the same.

| third idea, on the same lands | good eyes | bad eyes |
|---|---|---|
| **her trail examines them** | **0.29** / 16.3 | 0.94 / 13.5 |
| the same, deciding sooner | 0.57 / 17.3 | 1.39 / 13.8 |
| the same, shorter pieces of trail | 0.57 / 17.3 | 1.50 / 13.5 |

**Result: the final test was not started, practice says no (2026-12-29).** The trail guard keeps 92 % of what good eyes save, but with bad eyes she finds 87 % of the new squares, not 95 %. The guard stays off
(`--eyes-guard`); it only counts. Lands 1941-2000 were not played.

**How bad are the real eyes?** The 21 recorded walks, not steered by them: 15 % of all ways called closed (48 and 64 % on the bad day), and 20 of 196 ways she had walked before (10 %). That is near the good eyes here, but one
who follows the eyes comes to other places, so only the game can say.

## Live pairs, second time (written 2026-12-29, before any run)
Since the lost pair the explorer asks at every look and remembers (#483); that has not been tried live. The owner allowed the eyes to steer, beginning with one short run while they are at the PC.
1. Offline on the PC: `outdoor_obstacles/walked.py` writes `walked.json` for the weights in use. No pass, no steering.
2. One run of 60 seconds with the owner at the PC. Then the 6 pairs and the rule at the top of this page, unchanged. Rename the old `.dev-data/way_eyes_pairs` first.
3. **Stop at once and back to watching** when a run calls more than 35 % of the ways closed (`closed_share`) and climbs more than its partner, or when two pairs are lost.

**Against the good numbers (PC, 2026-12-29):** in the new areas 48 and 49 the same eyes had AUC 0.86 and 30 % false alarms. So at least half of the pairs begin in areas the eyes have not learned. In the rocky practice land eyes with 30 % false
alarms still saved climbs (`rocky/README.md`, version 2); live that is not known.
