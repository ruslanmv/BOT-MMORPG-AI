# Explore engine: an AI that finds its own way (plan and rules, written before any training, 2026-12-26)

**Owner's goal (2026-12-26):** one autonomous exploration engine for MMORPG-style worlds. Not accepted any more: an AI
that only repeats a route it was shown (the Veloren picture walker: a two-picture network, about half a second of memory,
one route). Kept as a **baseline**.

## What the AI may use while it plays
- the game picture, its own previous actions, and its own memory (the map it builds itself);
- **never** positions, the game's path finder, the world map, the referee or any other game data. The referee (positions)
  is used only to score runs and to label training data, exactly as in our other tasks. Zero privileged information and
  zero human help during the test.

## The world: mazes in Luanti (our own offline world, free, LGPL-2.1)
Cloud CPU, real keys and mouse, first person (changed from third person on 2026-12-26, before any recording: in a 2-block
corridor the camera behind the player looks into the wall). A small development mod builds a **corridor maze**
from a seed: 2-block-wide corridors, 3-block walls, crossings (3 and 4 ways), dead ends, a few loops, distinct but
non-unique wall textures and props so places can look alike (the hard part of place recognition). The mod can also put a
**wall into a corridor** during a run (the blocked path). Seeds never mix:

| Set | Maze seeds | Use |
|---|---|---|
| Training | 31001-31199 | teacher walks, DAgger, embedding training |
| Check | 32001-32020 | development checks |
| Practice | 33001-33040 | tuning thresholds |
| **Final (once)** | **37001-37020 navigation, 37101-37110 rerouting** | the test below, frozen engine |

## The engine (hierarchical)
1. **Place recognition:** a small CNN turns the picture into an embedding (128 numbers). Trained with a contrastive loss
   on training mazes: two pictures are "the same place" when the referee says they are within 1.5 m and 45°.
2. **Visual motion:** how far and how much it turned since the last picture, from the pictures (optical flow) and the
   keys it pressed; drift is fixed when a place is recognised again.
3. **Topological map:** nodes = places (embedding + rough pose), edges = how to get from one to the next (the key
   sequence and the steps it took). Crossings are detected from the picture (openings left/right/ahead). Loop closure =
   embedding match + motion agreement. A corridor that ends is marked a **dead end**; untried openings are **frontiers**.
4. **Exploration:** go to the nearest frontier; at a known crossing prefer an opening not tried yet; after a dead end, go
   back to the last crossing on the map and take another opening.
5. **Goal:** a destination picture is given. The engine looks for the best-matching node; if none, it keeps exploring
   until one matches. Route = shortest path on its own map.
6. **Local control (10 times a second):** a goal-conditioned network (current picture + the next node's picture) that
   steers, walks and jumps, learned by imitation, then DAgger; obstacle recovery from #373. Optional: curiosity-driven
   reinforcement learning for exploration, only if it beats the plain frontier rule on the check set.
7. **Blocked path:** if an edge cannot be passed (no progress, wall seen), the edge is marked blocked and the route is
   planned again.

## Pass rule (final, run once, engine frozen by sha256)
| Test | Rule |
|---|---|
| Navigation on unseen mazes (37001-37020): start, explore with an empty map, then a destination picture; 5 minutes | reach the destination in **at least 15 of 20** |
| Rerouting (37101-37110): a known route is blocked on the way | reach the destination in **at least 8 of 10** |
| Control rate | at least **10 decisions a second** on the sandbox CPU (measured in every run) |
| Privileged information / human help | **zero** (checked: the agent process gets only pictures; the run log lists every input) |
| Persistent map | required (saved, shown in the video) |

Compared on the same seeds with (a) **the original walker** (route-following baseline) and (b) **the same local
controller without persistent memory** (no map: it only sees and reacts). The engine passes only if it also beats both by
at least 5 navigation successes. Numbers fixed now; never changed after seeing a result.

**The original walker in a maze (made exact 2026-12-26, before any training):** its frozen network knows one Veloren route
and cannot be judged here, so baseline (a) is the **same method** (two pictures, no map, eight teacher walks of one
route) trained in a training maze and run on the final mazes.

Two points made exact on 2026-12-26, before any run in the game: (1) a run ends when the referee sees the player at the
destination, for every player alike; so an engine whose run goes on may conclude that a lookalike place is not the
destination. (2) The rerouting test takes the first 10 mazes from 37101 upward that have a second way to the destination
(some mazes have none; this follows from the layout alone).

Made exact on 2026-12-26, before any run with a blocked way in the game: the player explores (at least 2, at most 5
minutes) until it has passed the destination and stands at least 4 corridors from it, by corridors it walked itself, with
another way open. At that moment it gets the destination picture and a wall closes a corridor in the middle of its
shortest known way (never the next one). It then has 3 minutes. A run in which this never happens counts as **not
reached**. The player is told nothing about the wall. Every player is treated alike.

Made exact on 2026-12-26, before the freeze: "a second way" is `Maze.reroute_edge()`, as in the simulator since the start. A run
the machine breaks off without a result is played again from the start and marked. The old method plays navigation only;
without-a-map plays navigation only (the rule compares navigation). Script: `devtools/explore/maze_final.py`.

## The video (evidence, real gameplay, no staging)
Gameplay beside the AI's live map: nodes, explored corridors, frontiers, dead ends, recognised places, the planned route
and the current decision. Story, all in one run on a practice maze: empty map → explores → crossings → a dead end and back
→ another route → recognises a place it saw → gets a destination picture → finds the path blocked → plans again →
arrives. The key moment: it comes back to the same crossing and **chooses a different way because it remembers** where
the first one led.

**What every run saves (for the video and for checking the result; asked by the AI Video Studio, 2026-12-26):** one line
per picture with its time: the AI's own map so far, its own position estimate, the decision and why (new place,
crossing, dead end, going back, place recognised, path blocked, new route), the planned route and the destination
picture. Plus a clean film without overlays, 1920x1080 at 30 pictures a second or more, camera turns under about 100
degrees a second. The referee's true positions go to a separate file the engine never reads.

## Build order (each step tested before the next)
1. Maze mod + seeds + referee (layout, crossings, dead ends, block-a-corridor), unit-tested.
2. Recording: teacher walks (the referee's path finder, training mazes only) + random exploration pictures.
3. Embedding + crossing detector + visual motion; checked on check mazes (recall@1, loop-closure precision).
4. Topological map, frontier exploration, planner, blocked-edge replanning (first with a perfect-map oracle in tests).
5. Goal-conditioned local controller: imitation, then DAgger.
6. Baselines and practice runs; freeze; one final; video; publish only if PASS (and only with the owner's OK).

## Development results (not the final, no game yet)
`devtools/explore/maze_simulate.py`, maze layouts 31001-31100, made-up noisy senses, no pictures and no walking. It tests only
the map and the choices (`maze_memory.py`).

| Simulated senses | With memory | Same senses, no memory |
|---|---|---|
| Normal | 99 of 100 | 79-80 of 100 |
| Normal, a way is blocked | 91 of 92 | 65-68 of 92 |
| Twice as many lookalike places | 97 | 80 |
| Position drift twice as big (0.16 corridor per corridor) | 87 | 80 |
| Position drift three times as big (0.24) | **71** | 80 |
| Pictures match worse (noise 0.6 instead of 0.35) | **64** | 80 |

- **First version: 65 with memory, 80 without.** It stopped at places that only looked like the destination. Now it rules
  such a place out when the run goes on.
- **Memory helps only if the senses are good enough.** The vision step must reach a drift of at most about 0.16 corridor
  per corridor, and pictures of one place must match clearly better than pictures of different places. This is checked
  on the check mazes before anything is built on top.

(Two numbers are given where the made-up noise was drawn again later; the other rows were measured once.)

### The eyes, a first small trial (2026-12-26)
`maze_eyes.py` trained for 78 seconds on 8 mazes (31001-31008), looked at 2 it never saw (31009-31010): 98 places, each
seen twice from slightly different spots. Every place was matched to itself first, every open or shut way was right, and
the wall distance was off by 0.5 m on average. A place seen again usually matches better than its best lookalike, but
the two ranges still touch (0.72 at the low end against 0.65 at the high end).

The recorded pictures of those 2 mazes, seen by these eyes, then fed the memory map (`maze_simulate.py --eyes`), with
the destination given as **one single picture**. 40 starts and destinations per maze. The walking and the position
drift are still made up:

| | With memory | Same eyes, no memory |
|---|---|---|
| Navigation | 80 of 80 | 67 of 80 |
| A way is blocked | 65 of 65 | 53 of 65 |
| Navigation, twice the drift | 79 of 80 | not measured again |

Only 2 mazes, so this says "the idea works", not how good it is. The real check uses 60 training mazes and the 10 check
mazes. Still to build: walking by picture alone inside the game.

### First run inside the game (2026-12-26, one training maze, 60 seconds)
`maze_play.py`: picture in, keys and mouse out, no help. It explored **8 places in 60 seconds** and drew a map, but the
map had 12 places instead of 8 and one of them was mixed up. It stood **almost a metre off the middle** (0.96 m on
average), pressed against walls. Causes: the training pictures were taken at most 0.4 m off the middle, so near a wall
the eyes said 1.1 m instead of 0.3 m; and one open way counted as blocked, because distances far away were trusted too
much. Changed: pictures from wall to wall (mazes 31026 and up), the eyes learn distances as a logarithm (exact near
walls), and only distances under 7 m are used to steer. A run at the destination test comes after the new training.

Each stop takes about 4 seconds now (looking four ways, one decision, one corridor). The rule asks for 10 decisions a
second while walking; the walking is still a hand-written rule and its learned replacement is not built yet.

### Reviewed by the Windows PC worker, and what changed (2026-12-26)
The full review is in [explore-engine-review.md](explore-engine-review.md). Taken over:
- **It never gives up** (the PC's `maze_memory.py`). Eyes miss an open way now and then; the old memory then believed it
  had seen everything and stopped. Now it goes back and looks again. Run again here on 60 fresh mazes (39001-39060,
  simulated senses): no run gave up; 58 of 60 with 5% missed ways, 54 of 60 with 10%. Still weak: ways that are hard to
  see every time (35 of 60 when 10% of them are) and pictures that match badly (44 of 60).
- **A second and third look** just before walking (`maze_play.py`), turned a little, so one wrong look cannot shut a way.

Two faults in the tests above, found by the review and corrected:
- **The destination picture was too easy.** In the trial with real pictures (80 of 80, 65 of 65) it was one of the two
  recorded glances, so about half the time the player later saw the very same picture. Now it never sees that picture
  again. Those two numbers do not count; they are measured again on the 10 check mazes.
- **"91 of 92 with a blocked way" says little about rerouting:** only 39 of those runs met the blocked corridor (all 39
  arrived). The tools now count those runs separately.

The eyes' check now also reports missed and invented open ways separately, because a missed one costs far more.

### Eyes trained on all 60 mazes, and back into the game (2026-12-26)
On the 10 check mazes (32001-32010, never trained on, 490 places): it recognised **every place** (first match right
490 of 490), missed 0.05% of the open ways, invented none, and judged near walls to 20 cm.
With those real pictures but simulated walking (10 tries per maze; the destination picture itself never seen again):

| | With its map | Same eyes, no map |
|---|---|---|
| Reached the destination | 99 of 100 | 79 of 100 |
| With a blocked way | 90 of 91 | 68 of 91 |
| ... of the runs that met the blocked way | 20 of 21 | 30 of 52 |

**Inside the game** (training maze 31101, 85 seconds, real walking): 18 places visited, 18 places on its map, no
mix-up, every move ended where it believed, 0.18 m off the middle on average (first run: 0.96 m, 12 places for 8).
This maze was among the development seeds and no destination was reached in that time, so it shows that walking and
mapping work, not yet that it finds places. The practice mazes (33001 and up) test that next.

Walking by key is exact: holding W for the time meant for 3.0 m gave 3.02 to 3.10 m (six tries).

### First destinations inside the game, with the hand-written walking (2026-12-26)
Practice mazes never seen before, 5 minutes each, destination picture after 2 minutes of exploring. Seconds from
getting the picture to arriving:

| Maze | With its map | No map | Map quality |
|---|---|---|---|
| 33001 | 26 s | 108 s | 23 places for 23, no mix-up |
| 33002 | 110 s | 65 s | 46 places for 39, 4 mix-ups |
| 33003 | 122 s | **not reached** | 41 places for 42, no mix-up |
| 33004 | **not reached** | 44 s | hung on a wall corner from second 80 on, never noticed |
| 33005 | 152 s | 148 s | 54 places for 33, 3 mix-ups |

So 4 of 5 with the map and 4 of 5 without: **no advantage from the map yet**. Every failure and every split map came
from the walking: moves that ended more than a metre off, a way believed shut after walking 2 metres, and hanging on a
corner.

### Learned walking (2026-12-26)
`maze_steer.py`: a small network gets one picture and its own step count and decides, ten times a second, how far it is
to the next place, how far to correct sideways, how much to turn, and whether the way is shut. Learned by imitation from
6,000 pictures at exact spots in 20 training mazes. On 1,200 pictures from 4 check mazes: no shut way missed, no open way
taken for shut, 7 cm off ahead, 8.5 cm sideways, 3 ms per decision.

In the game, training maze 31101, 75 seconds: 15 places visited, 15 on the map, no mix-up, **every move right, 0.12 m off
the middle** (the hand-written rule on the same maze: 0.18 m). One decision every 100 ms (median). The first version
stopped 0.33 m late every time (the delay between seeing and stopping); it now brakes that much earlier.
Both walkers now also notice when the picture stands still while they push: they hang, and count the way as blocked.
Corrections from its own runs (DAgger) are built (`--poses`) but not used yet: there were no wrong moves to correct.

Still slow: about 4 seconds per place, most of it spent looking around. Next: the same practice with learned walking on
10 mazes.


### Practice in ten mazes, twice, and the first blocked ways (2026-12-26)
Practice mazes 33001-33010, learned walking, destination picture after 2 minutes. These mazes were used to improve the
engine, so the numbers show progress, not a final score.

| | Reached | Notes |
|---|---|---|
| With its map, before | 8 of 10 | 33005: the test gave it a picture of the sky (maze not loaded yet); 33010: wrong moves |
| Without a map, before | 6 of 10 | |
| With its map, faster looking | 9 of 10 | 33003 missed, 33003 and 33005 drew places twice |

What changed and what was learned:
- **The destination picture waits until the game shows the maze.** One failure was a fault of the test, not of the AI.
- **One glance at a place the map expects** replaces looking four ways. Known places take under 2 seconds.
- **Walking through known places adds up small errors.** Each corridor came out half a metre long; after four of them it
  stood one place further than it believed. What it walks too far now counts for the next corridor. 33003 (90 s) and
  33005 (31 s) were then reached with no wrong move and no place drawn twice.
- **It notices when it is lost:** two known places must agree that its position is wrong; then it corrects itself and
  drops the part of the map drawn since. Tested on its own; no run in the game has needed it yet.
- **Only some practice mazes test the map.** In many, the destination was not passed in the first 2 minutes, so the AI
  found it by exploring, not by remembering.

### Blocked ways inside the game, and the old method as opponent (2026-12-26)
**Blocked ways, mazes 33001-33010: 10 of 10 reached**, 15 to 78 seconds after the wall closed. In 5 the player walked into
the wall and planned again. In the other 5 it saw the wall before touching it; but because the place looked different, it
drew it as a new place and lost what it knew from there. Now three sides that still look the same are enough to know the
place, and the changed side counts as shut. These mazes were known; the new version is tested on 33011-33020.

**The old method** (`maze_route.py`): same network and training as the Veloren walker, eight teacher walks of one route in
training maze 31050. It walks that route alone in 9 seconds, so it learned what it was taught.

**On the same ten practice mazes (33001-33010, 5 minutes):** the old method reached 0 of 10 and got to 3 to 9 places; it hangs
almost at once where nothing looks like its route. The explore engine reached 9 of 10 there (before its latest fixes).

**Blocked ways in ten mazes never played before (33011-33020): 10 of 10**, 13 to 160 seconds after the wall closed; two took
160 of the 180 seconds. In 33016 it noticed that it was lost and found itself again. The rule "same place, one side shut"
hardly ever triggered: its limit was too strict. Measured on the check mazes with one of four sides changed:

| Limit for the three other sides | Same place known | Neighbour taken for it |
|---|---|---|
| 0.75 (tried first) | 22% | 0 |
| 0.50 | 71% | 0 |
| **0.40 (now)** | **84%** | 0.1% |
| 0.30 | 92% | 0.6% |

When the destination is on its map but every known way is shut, it now tries the new way that leads towards it. In 300
simulated mazes both changes together made no clear difference (misses 257 against 253, blocked ways 270 against 269);
the game decides.

### Practice with the version of #389, and a circle (2026-12-26)
- **Ten fresh mazes, nothing blocked (33021-33030): 10 of 10**, 6 to 126 seconds.
- **The same AI without its map (33001-33005): 5 of 5**, 22 to 175 seconds. So on easy mazes it also arrives without memory, only
  later. The final asks for 5 more mazes than without the map. **That may fail even if the engine itself does well; the rule stays.**
- **Blocked ways again (33013, 33016, 33018): 2 of 3.** 33018 went round in a circle: a dead end looked like a place four
  corridors away, it believed it was there, dropped the last three places from its map, noticed the mistake, and was fooled
  again. Now a lookalike that fooled it once is not believed a second time.

- **Without its map on the same ten fresh mazes (33021-33030): 5 of 10**, with the map 10 of 10. The map is what wins there.
- **33018 again with the fix: still not in time**, but no circle any more. The lookalike fooled it once (about 20 seconds), then it
  searched nearly the whole maze, found the new way and was on it when the 3 minutes ended.

- **Blocked ways with the fix, five more fresh mazes (33031-33035): 5 of 5**, 28 to 85 seconds.
- **An unfair start, found by the video session before the freeze:** the old method's clock started 0.8 s after it was put down, while
  the game could still show an empty screen; its first steps were made blind. The explorer had already waited. Now the clock of
  every player starts when the picture is there. **The old method's "0 of 10" is withdrawn** until its ten mazes are repeated.

- **The old method again, with the fair start (33001-33010): 0 of 10**, 3 to 11 places. The number stands. The video session measured
  it separately: 0 of the first 5, with the same number of places.
- The new AI with the same start: 5 of 5 (33001-33005), 13 to 90 seconds.

**Frozen on 2026-12-27** (`explore-results/frozen.json`: sha256 of the code and the networks, and the final mazes). The final starts now; every
maze is played once per player.

## The final: PASS (2026-12-27, played once, `explore-results/final.json`)
| Rule (written before the test) | Needed | Result |
|---|---|---|
| Reach the destination in mazes never seen (37001-37020) | 15 of 20 | **19 of 20** (8 to 124 s; missed 37013) |
| Reach it when a known way is blocked (37101-37110) | 8 of 10 | **10 of 10** (19 to 149 s) |
| More than the same AI without its map | 5 more | 19 against 6 |
| More than the old method (one route by heart) | 5 more | 19 against 0 (it got to 2 to 17 places; the engine to 26 to 49) |
| Decisions a second | 10 | 10 in every run |
| Map saved | yes | yes, all 30 |
| Pictures only, no help | yes | yes (by design of the player; the referee's position goes only into its own log) |

**What to say with it, always:**
- In **37105** the player never came near the closed corridor: it happened to choose another way. That run counts by the rule but shows
  nothing about finding a way round. In the other nine it stood in front of the closed way or walked into it, and planned again.
- The sandbox restarted during the old method's 37018. By the rule that maze was played again from the start and is marked. Nothing of the
  engine's own part was touched.
- These are **mazes with flat corridors in one game** (Luanti). Open land, hills, water, fights and other players are not tested here.
  It is no result about Veloren or any other MMORPG.

**Filmed again after the test** (video session, frozen code; the scored numbers stay as they are): 37108 reached in 83 s (scored 86), 37013
reached 7 s before the time limit (scored: time ran out), 37101 in 14 s (scored 149). So single times vary a lot between two runs of the same maze.
Idea for a next version, from the 37013 film: the destination was found by "checking the best match again" only after all 49 places
were on the map. Trying the best match earlier, while exploring, may save that time. It needs new final seeds.

The seeds 37001-37020 and 37101-37110 are used up: a changed engine needs new ones.

## Which games get this technology next (owner, 2026-12-26: new games, or good-looking models done again)
Same steps in each world: recognise places, draw the map, explore, go to a picture. The rule is written before training, and
one final test decides.

| Order | World | Why | Where |
|---|---|---|---|
| 1 | **Veloren**, open land | our best-looking free MMORPG-style world; replaces the hidden route walker | Windows PC |
| 2 | **Luanti, open landscape** | same game as the mazes, now with hills, trees and water; no corridors to help | cloud |
| 3 | **Xonotic**, whole arenas | fast and good-looking; the fighter learns to find its way too | Windows PC, after the fighter |
| 4 | **Flare**, dungeons from above | an RPG with real quests; the map lets it come back to a quest giver | cloud |

Not for driving and flying (SuperTuxKart, CarRacing, FlightGear): they follow a track or hold a course and need smooth
steering, not a map. In open land there are no corridors, so "which ways are open" must be learned from pictures again; that is the
main risk of steps 1 and 2.

## The open landscape in Luanti, step 1: does it know a place again? (written 2026-12-26, before any recording)
Real hills, trees and water of the game's own world maker, first person. A place is a point on a grid of 6 m; a way is **open** when
6 m straight ahead can be walked (1 block up at most, 3 down, no water, no tree).

| Set | World seeds |
|---|---|
| Training | 41001-41060 |
| Check (never trained on) | 42001-42010 |
| Practice / final (untouched) | 43001-43040 / 47001-47020 |

**This step is good enough to go on when, on the check worlds:** the right place matches best in at least 80%, a place 6 m away is
taken for it in at most 1% (at a limit chosen on the training worlds), and "is this way open" is right in at least 90%. Otherwise
the pictures or the network change first; no map or walking before that.

**First try (2026-12-27): not good enough, two of three limits missed.** Trained on 60 worlds, measured on the ten check worlds:

| | Needed | Maze eyes as they are | New eyes |
|---|---|---|---|
| Right place matches best | 80% | 64% | 78% |
| A place 6 m away taken for it (limit from the training worlds) | at most 1% | - | 0.07% |
| "Is this way open" right | 90% | 79% | 87% |

Look twice at the second line: at that strict limit the right place was recognised in only 0.4%, so it is met but worth nothing yet. And
always saying "open" would already be right in 83%; half of the closed ways were called open.

**Why:** the player looked straight ahead, so a step or a drop at its feet was not in the picture. And the label was measured from the grid
point, while the player stood up to 1 m beside it and turned up to 10 degrees. **Changed (pictures and labels only, not the rule):** it looks
26 degrees down, and the label is measured from where it stands and looks. All 70 worlds are recorded again.

**Second try: does not count (2026-12-27).** The recording crashed at a place on the edge of the height map (43 of 60 and 6 of 10 worlds), and the
training started anyway. Looking for the cause showed a worse mistake that was in the first try too: ways near the edge were labelled
"closed" only because the map ended there, while the picture shows open snow. So the first try's "87% open ways right" was measured with partly
wrong labels. **Changed:** places stay 15 m inside the map, the player never stands in water or a tree, it looks 17 degrees down (26 lost
too much of the horizon: 64% recognised), three visits per place, more varied pictures in training, and the training refuses to start unless
all worlds are there. The rule stays.

**Third try, correct labels (2026-12-27): still not good enough, one of three limits met.** 59 training worlds (41060 has no large enough piece of
land), all ten check worlds:

| | Needed | Result |
|---|---|---|
| Right place matches best | 80% | **87%** (42003: only 44%, flat snow everywhere) |
| A place 6 m away taken for it (limit from the training worlds) | at most 1% | 2.1% |
| "Is this way open" right | 90% | 89.4% (always saying "open": 88%) |

Even obstacles nearer than 1 m were missed in 31%, so the network does not see enough detail. **Next:** two versions, one of them keeping more of where
things are in the picture; both learn to tell a whole place from its neighbours, not only single views, and the training pictures are no longer
moved so far sideways that "straight ahead" changes. The choice between them is made on ten training worlds kept aside (41050-41059), not on the check
worlds: those have been looked at three times already, and choosing on them would flatter the result.

**Choosing the fourth version, on ten training worlds kept aside (41050-41059), 2026-12-27:**

| | Needed | Coarse | Fine |
|---|---|---|---|
| Right place matches best | 80% | 87.3% | 85.8% |
| A place 6 m away taken for it | at most 1% | 0.55% | 0.55% |
| "Is this way open" right (always "open": 85.4%) | 90% | 92.0% | 92.0% |

Finer pictures bring nothing, so the **coarse** one is chosen (same shape as the maze eyes). Decided before looking at the check worlds: it is trained once
more on all 59 training worlds with the same settings and then measured once on 42001-42010; that number counts. A warning about the middle line: with
the limit taken from only a quarter of the training worlds it would be 2.3%, so that number moves a lot with the choice of worlds.

### Open landscape, the chosen eyes: two of three rules (2026-12-27)
The coarse eyes, trained on all 59 usable training worlds, had one check on worlds 42001-42010:

| Question | Result | Rule | |
|---|---|---|---|
| Right place first | 85.5% | at least 80% | ✅ |
| Is this way open? | 90.7% (always "open": 88.1%) | at least 90% | ✅ |
| A place 6 m away taken for it | 2.25% | at most 1% | ❌ |

So still no walking outdoors. On the ten training worlds kept aside the last number was 0.55%: the limit does not carry
over to new worlds well enough. It also still says "open" for 49% of the blocked ways. Next: work on both with
training worlds only.

## In the app (2026-12-27)
▶ Play can start the explorer in a new Luanti maze and shows its map live. The app has an exact copy of the version that
passed the final (`devtools/explore/to_app.py`, `--check`). `devtools/explore` stays the developer version. Tested on Linux
with X11; on Windows it stays off until its own test.

**Does the app's version play as well as the tested one?** The first two full games through ▶ Play: one found, one not (time
ran out). So, with the rule written before playing (at least 8 of 10, nothing else running), ten more new mazes
(100101-100110) through ▶ Play: **10 of 10 found**, after 128 to 259 seconds. Together 11 of 12. Pressing ■ Stop took 4.4 s until
the game was closed.
