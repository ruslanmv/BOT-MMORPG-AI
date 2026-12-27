# Evaluation protocol: keep the route through a long fight

Written on 2026-12-27, before any strategy was run. It turns [plan.md](plan.md) into exact rules for milestones 1–3.
Numbers here are never changed after a scored run; a mistake in the rules is written down under "Changes".

## What is compared
One mapper, one registration method, one decision rule, one starting map. Only the strategy during the fight differs:

| Strategy | Position in the fight | The saved map |
|---|---|---|
| `freeze` | stays at the last verified place | untouched |
| `continuous` | follows every accepted movement | every accepted movement is written at once |
| `temporary` | follows every accepted movement, kept apart | untouched; the track is thrown away afterwards |

**One rule for "how far can I be?" (missing in the plan, needed for a fair test).** Every strategy has a search circle.
It grows by 3% of the distance it tracked, and by the top walking speed for every second it did **not** track. `freeze`
tracks nothing in a fight, so its circle grows the whole time. Nobody gets a circle chosen by hand.

## What the mapper may see
Minimap crop, small scene picture, time, capture state, the goal, and the marked start and end of the fight **when the
replay reaches them**. The answers (`answers.json`: true place, level, good exits) are opened by the scorer only. A test
changes every answer and checks that all decisions stay the same.

Survey walks also carry the **level** ("upper", "lower") set by the person who walked. The mapper cannot find out levels
alone; in a scored fight it is told nothing about the level.

## Scored set (synthetic), areas 9001–9010, run once after the freeze
Development uses areas 1–199 only. Every area gets its own survey map; it is restored before every trial.

| Group | Trials | What happens |
|---|---|---|
| `same_road` | 5 | the fight ends on the road where it began |
| `other_road` | 5 | the fight ends on a different road, clear view |
| `twin_mist` | 5 | the fight ends at a place that has a double on the map, in mist; the minimap was readable most of the time |
| `bridge_clear` | 5 | the fight ends on or under a bridge, clear view |
| **resolvable** | **20** | at least 10 fights last 90 s or more, 15 end on another road or level |
| `bridge_mist` | 5 | on or under the bridge in mist: nobody can know the level |
| `twin_blind` | 5 | a place with a double, in mist, after a long time without the minimap |
| **ambiguous** | **10** | right answer: no advice |
| `teleport` | 10 | defeat or teleport with a loading screen: never a walking link |

The mix decides the average, so results are always shown **per group** too.

## Scoring
- The clock starts at the later of "last wave over" and "minimap readable again". Only the **first confident advice** counts.
- **Correct** = place within 8 m, right level, and the advised way within 8 m of a shortest way to the goal (up to 10%
  longer is fine). No advice in 5 seconds = a miss.
- **Ambiguous trials:** any confident advice is a failure.
- **False permanent link:** a link in the saved map that does not lie on a real road of its level (8 m), or runs against a
  one-way drop. Counted per link and per trial.
- Always reported: time to recover, distance of the first wrong decision, reasons for staying silent, 95% intervals.

## Gates (from the plan)
1. `temporary` gets at least 16 of 20, and at least 8 of 10 among the fights of 90 s or more.
2. Zero false permanent links in all 40 trials.
3. No advice in all 10 ambiguous trials.
4. "The extra tracking helps" may be said only with at least 4 more correct decisions than the better simple strategy and
   no more false links.

## Second set: a real game picture
Recordings from Luanti, our own offline world, with the game's own minimap. Movement is scripted by us, so it is a test of
the pictures and not of a player. Development worlds 51001–51099, scored worlds 52001 and up. Scored separately, never mixed
with the synthetic numbers. **No Genshin Impact recording exists here, so nothing below is a Genshin result.**

## Changes
- **2026-12-27, during development (areas 1-12 only, nothing scored yet).** Three mistakes in the mapper were found and fixed; no number in
  this protocol changed. (1) "Several pictures must agree" compared every picture with the last one within 5 pixels, so a walking player
  was never found and all three strategies entered every fight without a place: they could not differ. Now each step between two pictures
  may be as long as walking allows. (2) Scene pictures were kept only when unlike the last kept one; the bridge railing looks the same from
  every side, so the upper level kept no picture on the bridge and its level could never be told. Now a picture is kept when nothing like it
  is kept at that place and level. (3) A new wave before the place was verified kept a new checkpoint; it now keeps the first (plan).
- **2026-12-27, added before the scored run, at the owner's request ("measure recovery after prolonged combat").** A fight-length sweep,
  scored separately and never mixed with the numbers above: areas 9101-9105 (never used before), groups `other_road` and `twin_mist`, fights
  of 60, 120, 240 and 480 seconds, one trial per area, group and length (40 trials, three strategies). Reported per length: correct,
  confident wrong advice, false links, time to recover. No gate.
- **2026-12-27, before the freeze, seen in practice (areas 120-125; nothing scored yet).** Two mistakes in the made-up world, none in the
  mapper. (1) In area 123 the one-way drop was the only way back, so the survey could not be walked. A drop now always has another way
  back; areas that worked before stay the same. (2) One `twin_blind` fight lasted 47 s: too short to reach the other double, so the
  place was not ambiguous, and the (right) advice counted as a failure. The dark part now always lasts long enough to run to either
  double. Every gate stays as it was.
- **2026-12-27, before the freeze, known limit left as it is.** Practice area 121, `other_road`: all three strategies knew the place to 0.1 m but
  advised a way 12% longer than the best (allowed: 10% + 8 m). The bridge road ends at the goal, but on the survey nobody stepped from
  there onto the ground road, and the map joins only what somebody really walked. That rule stays; such trials count as failures.
- **2026-12-27, before the freeze.** The sweep announced above is now in the code (`replay.py sweep`, `score.py --sweep`). The normal trials
  are unchanged, pixel for pixel (checked in area 130, all seven groups).
- **Always reported, for every group:** confident wrong advice (a first advice that is not correct). The protocol scores teleport trials on
  links only; a wrong first advice there is still shown.

## Round 2, after the map gaps were closed (written 2026-12-27, before its areas were opened)
Round 1 (areas 9001-9010 and 9101-9105) found gaps in the map: 4 of 40 long-fight trials ended with "no walked way". The cause was in the mapper: a
road that ended less than a step after its last point was never joined to the crossing it had reached. Two changes, nothing else: such a road is
joined to the known point the player stands on, and a place the player names becomes a point of its own.

- **New areas:** 9201-9210 (the same 40 trials and gates 1-4) and 9301-9305 (the same 40 long-fight trials). Once, after a new freeze.
- **Extra gate 5:** not one of the 40 long-fight trials of `temporary` may end with "no walked way from here to the goal".
- Not expected to change: after 8-minute fights at a double in mist it may still be silent. Nothing was done about that.
- Areas 9001-9010 and 9101-9105 are practice areas from now on.
