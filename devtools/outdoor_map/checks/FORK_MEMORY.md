# Does she remember which path led nowhere?

`fork_memory.py` runs the real explorer in a practice world with a fork. One branch is a road and ends at a cliff. The other has no
road and leads to open ground. The cliffs are not on the minimap. Visit 1 begins with an empty memory (240 pretend seconds), visit 2
at the same start with the saved map (150). The straight way to the open ground takes about 55 seconds.

    python devtools/outdoor_map/checks/fork_memory.py --seeds 1 2 3 4 [--pictures FOLDER]

Going into the dead end once is fair. Staying there, or going there again, is not.

## The rule (written 2026-12-28, before any change to the explorer)
Worlds 1-8 are for building. Worlds 101-116 are for one final run, with the code frozen. A change passes when all of this is true there:
1. Visit 1: open ground reached in at least 13 of 16.
2. Visit 2: open ground reached in at least 14 of 16.
3. Visit 2: into the dead end again in at most 1 of the worlds where visit 1 had been in it.
4. In the usual practice worlds (`road_compare.py`, 1461-1468 and 1501-1508) at least 95 % of the new squares of today's explorer,
   and no more seconds in water.

It is a made-up world: passing says the memory works, not how well she does in the game.
Not tested yet: a drop that can only be taken one way, a way back that becomes blocked, and going back to a named place.

## Today's explorer (code 212c9ce, worlds 1-8, `results/fork-today.jsonl`)
| | Visit 1 | Visit 2 |
|---|---|---|
| Open ground reached | 2 of 8 | 2 of 8 |
| Went into the dead end | 7 of 8 | 1 of 8 (world 3, where visit 1 had not been in it) |
| Seconds in the dead end, where it went in | 110 to 210 of 240 | 4 |

So the saved map does keep her out of a dead end she knows (0 of 7 went in again). What fails is **getting out of it the first time**,
and choosing the untried branch afterwards. Why, from the step log of world 1:
- The far target is always a place behind the cliff, because the minimap does not show cliffs. After a wall the next target is again behind it.
- One new square now and then keeps setting the "nothing new for a minute" clock back, so the way out along her own trail did not begin in
  the 150 seconds logged.
- From the code, not yet proven by a run: `edge_score` counts squares behind a known wall as unknown ground, so the dead end looks like
  the best place to go back to.
World 4, visit 2 ended with "lost": the plain practice ground gives little to match.

## First try at a fix: `dead_ends.py` (switched off; visit 1, worlds 1-8, `results/fork-dead-ends-1.jsonl`)
No goal behind a known wall; three walls close together with little new ground mean "walk back along the own trail and try something else".

| | Before | First version | Way back costs 0.15 | Way back costs 0.4 |
|---|---|---|---|---|
| Open ground reached | 2 of 8 | 3 of 8 | 3 of 8 | 2 of 8 |
| Seconds in the dead end, where it went in | 110-210 | 50-129 | 83-171 | 83-181 |

The last two also wait longer before they call it a dead end. She leaves the dead end now, but then walks past the untried branch or
back to the start: on the minimap the branch looks like the cliff beside it. **Not good enough, so it stays off.** Next: at the fork,
try the ways that are not known as walls one after the other, a short piece each; in the game the wall eyes can say which look open.

## Second try: the side ways (`dead_ends.Probe`, still switched off; worlds 1-8)
Out of the dead end along her own trail; where the trail turns, first straight on, where another branch would go; the sides only after
that. Rows: `results/fork-side-ways.jsonl` (B), `results/fork-side-ways-map.jsonl` (C).

| | Today's explorer | B: side ways | C: B, and with a saved map first along the old path to its edge |
|---|---|---|---|
| Visit 1: open ground reached | 2 of 8 | 4 of 8 | same code as B |
| Seconds in the dead end, where it went in | 110-210 | 77-136 | |
| Visit 2: open ground reached | 2 of 8 | **0 of 8** | 2 of 8 |
| Visit 2: into the dead end again | 1 of 8 | 0 of 8 | **5 of 8** |

**Not good enough: the first visit is better, the second is not.** The final worlds 101-116 were not used. C is taken out again. What is
missing is not one more rule for the next step. She keeps places (squares, walls) but no list of branches: "this branch: dead end,
that branch: not tried, that one: open". Next: save the forks with the map (place, ways, what became of each) and choose the branch first.
Also: she needs 60 to 90 s in the dead end before she calls it one.
