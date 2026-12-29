# Ten pairs: does the climbing repair help in the game?

Written 2026-12-28, before any run. A new experiment beside [the six pairs](../outdoor_map/checks/WAY_EYES_PAIRS.md), whose result stays as it is. **Nothing here starts by itself:** the owner says when, and is at the PC.
**Before the first pair:** the way eyes are approved for exactly these weights. Straight ahead has passed (44 and 49 of 50). The sides wait: the owner asks nobody to mark pictures any more (2026-12-28, 22:05 UTC); how they are decided instead is the owner's word. Also `incidents.py` read, no code change from the first to the last run.

- **10 pairs of runs of 6 minutes**, one as she is today, one with the approved way eyes. At least 5 places, two pairs each at most, with rocks near.
- Both runs of a pair start at the same place, with a copy of the same saved map and the same settings and healing. Which goes first is drawn by lot before the first run and written here.
- Exploring only: no fights looked for, no chests, no farming, no level-up. Every safety rule of the explorer stays as it is.
- A pair counts when both runs last at least 4 minutes. A broken pair is played again, two repeats in all. Every early end is listed.
- Stop at once: a fall that kills, or health at the stop limit twice in the runs with the eyes.

## Passed when all hold (the owner's targets)
| | with the eyes, all counted pairs together |
|---|---|
| wall encounters a minute (`climbs`) | at least 50 % fewer |
| again at a place she knew (within 10 pixels of an earlier one, the same way) | at least 75 % fewer; judged only with 8 or more in the runs without, otherwise "too few to say" |
| new squares a minute | at least 95 % |
| times a person had to step in | at least 50 % fewer, or none in both |
| falls that kill | 0 |
| better pairs | at least 8 of 10: fewer wall encounters than its partner, and at least half its partner's new ground. Equal is a tie, not better |

Also written down: seconds to get off a rock, early ends, lost health, milliseconds a look, share of looks with all three ways closed (0.48 and 0.64 in the six pairs: the sign to watch).

## Why 6 minutes and not 90 seconds
From 148 practice lands played both ways (repair: 60 % fewer), 10 pairs drawn 4,000 times: how often does a repair **that works** pass the three rows that can be counted there (half as many encounters, 95 % new ground, 8 of 10 pairs)?

| a run | 1.5 min | 3 min | 4.5 min | 6 min | 9 min |
|---|---|---|---|---|---|
| passes | 53 % | 63 % | 76 % | **85 %** | 93 % |

Runs of 90 s would throw a good repair away every second time. 6 minutes are 2 hours of play in all; it can be cut into evenings, pair by pair. In the game the gain may well be smaller, then it passes less often.

## The program (2026-12-29, before any run)
`ten_pairs.py` says what comes next, plays it (PC only), takes the notes about help by a person and says passed or not; `tests/test_ten_pairs.py`. Order by lot, does the pair begin with the eyes: yes, yes, yes, no, no, no, no, yes, no, yes. Places A to E, two pairs each.
"Again at a place she knew" counts every such rock, also those a few seconds after the last one (`incidents.py` gives these another cause first). It changes no limit.
**If only "straight ahead" may steer** (the owner's decision, open): on 180 practice lands that brings 55 % fewer recoveries, close to the asked 50 %. Drawn 4,000 times, a repair that works like that passes the three rows above in **70 %** of the cases, not 85 %. The limits stay as the
owner set them; a near miss is told with its numbers and not turned into a pass.

## Made stricter (2026-12-29, still before any run)
A review found that two versions that walk nowhere would have passed: no encounters in both counted as "better". Now:
- **Enough to compare with:** without the eyes at least 40 wall encounters, 240 new squares and 8 known places in all, and a note for every counted run (also "0 times helped"). Otherwise the answer is "cannot be said", neither passed nor failed. "Too few to say" in one row no longer passes.
- What is bad by itself still fails: a fall that kills, or a missed limit when there was enough to compare.
- `run` refuses to go on after a noted deadly fall, or after health at the stop limit twice with the eyes.
- Drawn again 4,000 times from 140 practice lands ("straight ahead only", 6 minutes): passes 66 % instead of 67 %, enough to compare in 99.9 %. The stricter rule hardly costs a good repair anything.
