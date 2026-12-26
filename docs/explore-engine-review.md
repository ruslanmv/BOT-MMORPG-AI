# Explore engine: review by the Windows PC worker (2026-12-26)

Reviewed at `58440f0` (after PR #381). Question from the owner: is the exploration engine working, and what would give
better results? Rules and plan of the engine itself: [explore-engine.md](explore-engine.md).

## Short answer

The **thinking part works**: the map the AI builds itself and the choices it makes from it. The **playing part does not
work yet**: in its first run inside the game the map was wrong and the player stood against the walls, and it has not
tried to reach a destination in the game at all. It is also still a maze engine, with every place 3 metres from the
next; nothing in it has been tried in an open MMORPG world.

| Part | State | How it was checked |
|---|---|---|
| Mazes, referee, blocked corridor | Works | its tests pass here (Windows, 19 of 19 with the new ones) |
| Memory map and choices (`maze_memory.py`) | Works in the simulation | reproduced 99 of 100 and 91 of 92; unused mazes 31101-31199: 99 of 99 and 88 of 88; 14x14 mazes: 49 of 50 |
| Speed of a decision | Fine | 0.1 ms on 7x7, under 5 ms at worst on 14x14 |
| Eyes (`maze_eyes.py`) | Promising, not confirmed | only the cloud's trial on 2 mazes; the pictures and the trained eyes are not on this PC |
| Playing in the game (`maze_play.py`) | Not working yet | the cloud's own first run: 12 places on the map for 8 real ones, one mixed up, 0.96 m off the middle; about 4 seconds per stop against a rule of 10 decisions a second |
| Measuring its own movement from the pictures | Not built | the map assumes every walk ends exactly one corridor further |
| Learned walking, the two baselines, the final | Not built | |

The game part could not be run here: the maze world needs Linux (Xvfb), and there is no Luanti on this PC.

## What the stress test found

`devtools/explore/maze_stress.py` (new, with tests) runs the same memory with harder made-up senses on mazes
31001-31100. It is not a result of the engine: no pictures and no walking.

| Case | Reached | How the failures ended |
|---|---|---|
| Normal | 99 of 100 | 1 gave up |
| The eyes miss an open way 2% of the time | 91 | 9 gave up |
| ... 5% | 82 | 16 gave up, 2 out of time |
| ... 10% | 59 | 39 gave up, 2 out of time |
| 5% missed, but two glances per way | 98 | |
| 10% missed, two glances | 95 | |
| The eyes see an open way that is not there, 10% | 100 | |
| Position drift twice / three times as big | 87 / 71 | the map merges and splits places |
| Pictures match worse | 64 | 36 out of time; a place was split in every run |

**The weak spot is an open way the eyes do not see.** The engine then believes it has explored everything and stops.
The plain simulation hides this, because its made-up eyes always see every way. A way seen by mistake costs almost
nothing: the engine walks up, finds it shut and remembers that.

Three more things to know. In the blocked-way test only 39 of the 92 runs met the blocked corridor at all (all 39 then
arrived), so "91 of 92" says less about rerouting than it seems. In the trial with real pictures, the destination
picture is one of the two recorded glances of that place, so half of the time the engine later sees the very same
picture; a fair test keeps the destination picture apart. And even in normal runs the map has small mistakes (a wrong
merge in 8 of 100 runs, a split place in 14) that happen not to matter in a small maze.

## Suggestions, in the order that should pay off most

**1. Never give up while the destination is not found.** When every known way has been tried, go back and look again,
starting with the places seen least often and the sides counted as shut. Look twice at every way, from slightly
different angles, and count a way as open if either look says so. Proof: `maze_stress.py` reaches at least 95 of 100
with 5% missed ways and a single glance. (In the game two glances may make the same mistake, so the first half of this
point matters more than the second.)

**2. Train the eyes for what hurts.** Tune the "way is open" answer so that it almost never misses an open way, even if
it then sees a few that are not there. Report missed and invented ways separately on the 10 check mazes, after training
on the 60 training mazes. Keep a third glance of every place only for destination pictures. Proof: under 1% missed
ways on the check mazes; destination found from the held-out picture.

**3. Measure the real movement in the game.** Today the drift is a made-up number and the player assumes it walked
exactly one corridor. Record where each walk really ends (referee, for scoring only) and build the picture-based motion
estimate. Proof on 10 training mazes, 2 minutes each: drift at most 0.16 corridor per corridor (the engine's own
limit), no mixed-up place, as many places on the map as were really visited.

**4. Only then the destination test in the game**, on the check mazes, together with both baselines. Count rerouting
only in runs where the blocked corridor was really met, and report that number.

**5. Speed.** A stop takes 4 seconds because it turns four ways every time. At a place it already knows, one look is
enough to confirm it. The learned walking (10 decisions a second) replaces the hand-written "hold W for 3 metres".

**6. Out of the maze.** An MMORPG world has no 3-metre grid. A new place should start when the view has changed enough,
with free directions instead of four. Veloren on our own offline server is the natural second world: the tools exist,
and the picture walker that passed there can serve as the walking part between two remembered places.

## Plan

| Step | Who | Done when |
|---|---|---|
| A. "Look again" instead of giving up; two glances | cloud session (engine) | stress test: 95 of 100 or more at 5% missed ways |
| B. Eyes on 60 mazes, missed ways under 1%, destination picture held out | cloud records; this PC can train on its GPU once the pictures are in the shared area | check mazes: numbers written in the doc |
| C. Real movement measured, motion from pictures | cloud session | 10 mazes: drift within 0.16, no mix-up |
| D. Destination and rerouting in the game, with both baselines | cloud session | check mazes, block-met runs reported |
| E. Faster stops, learned walking | cloud session; GPU training here | 10 decisions a second measured |
| F. Freeze and play the final once | cloud session | the written pass rule |
| G. Second world without a grid (Veloren, offline) | this PC | a rule written first, then a practice task: find a landmark from a picture |

Steps A to C come first because each removes a cause of a wrong map; the final rule (15 of 20, 8 of 10) is not touched.

## How to run the checks again (no game needed, a few seconds each)

Run from the repository root with the project's Python.

- The engine's own tests and this review's: `python -m pytest tests/explore -q --no-cov`
- The plain simulation (the numbers in explore-engine.md): `python devtools/explore/maze_simulate.py --seeds 31001-31100`
- The stress test of this review: `python devtools/explore/maze_stress.py --seeds 31001-31100`

Use development mazes only (31xxx); both tools refuse the final's mazes (37xxx). After a change to `maze_memory.py`,
run the stress test again and compare with the table above.

## Built: look again instead of giving up (2026-12-26, plan step A)

`maze_memory.py` no longer stops with "everything explored". When every way it knows is tried, it goes back to the
places it looked at least, tries shut ways once more, and at last the sides that never looked open. A way that turns out
to be open is open again on the map.

While building it, the stress test was made as strict as the game player: `maze_play.py` looks once more just before it
walks. **With that look, the old engine was far worse than the first table above says**: one wrong look shut a way for good.

Measured on mazes 39001-39200, which belong to no set and were not used while building (made-up senses, no game):

| Case (made-up senses) | Before | After |
|---|---|---|
| normal | 196 of 200 | 199 of 200 |
| a way is blocked | 184 of 185 | 185 of 185 |
| eyes miss an open way 2% | 173 of 200 | 193 of 200 |
| eyes miss an open way 5% | 145 of 200 | 191 of 200 |
| eyes miss an open way 10% | 91 of 200 | 176 of 200 |
| miss 5%, two glances | 195 of 200 | 199 of 200 |
| miss 10%, two glances | 186 of 200 | 200 of 200 |
| eyes invent an open way 10% | 197 of 200 | 197 of 200 |
| miss 5%, also just before walking | 40 of 200 | 173 of 200 |
| miss 10%, also just before walking | 8 of 200 | 154 of 200 |
| 5% of the ways are hard to see | 104 of 200 | 156 of 200 |
| 10% of the ways are hard to see | 40 of 200 | 118 of 200 |
| everything a bit wrong | 47 of 200 | 132 of 200 |
| position drift twice as big | 189 of 200 | 193 of 200 |
| position drift three times as big | 159 of 200 | 169 of 200 |
| pictures match worse | 148 of 200 | 148 of 200 |
| 10x10 maze | 100 of 100 | 100 of 100 |
| 14x14 maze | 96 of 100 | 97 of 100 |
| 14x14 maze, a way is blocked | 97 of 100 | 98 of 100 |

No run gives up any more; those that fail run out of time. The target of step A (95 of 100 with 5% missed ways) is met
on average over all mazes tried when only the looks at a place can fail (191 of 200 here, 99 of 100 and 94 of 99 on
31001-31199). It is **not** met when the look before walking can fail too, or when some ways are hard to see every time.
So the eyes still matter most (step B), and in `maze_play.py` a second look, slightly turned, before calling a way shut
should pay off. Drift and poor picture matching are hardly helped by this change.

Tried and dropped: more tries for corridors it had already walked (no better on the fresh mazes, once worse: 141 instead
of 154). `maze_why_late.py` shows what the runs that never arrive spend their time on. Not tried in the game yet.
