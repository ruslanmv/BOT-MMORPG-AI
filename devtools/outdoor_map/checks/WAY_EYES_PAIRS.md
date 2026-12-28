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
