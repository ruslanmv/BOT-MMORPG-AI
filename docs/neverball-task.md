# Neverball: roll the ball to the goal

Started 2027-01-02 on the owner's word "Start a new game". AI Video Studio session. **This page was written before any practice.**

[Neverball](https://neverball.org) 1.6.0 (free, GPL-2 or later): you tilt the floor, the ball rolls. Collect enough coins and the goal opens; get the ball
into it before the time is up. Fall off and the try is over. The game ships with 183 levels in 8 packs.

Why this game: it looks good, it runs here, and it saves its own replays, so a tested run can be filmed afterwards exactly as it was. It is not held out
(`held_out.py neverball`). It goes to the website only, not into the app's list.

## What plays
A program that **looks ahead**: it copies the state of the game, tries short futures in the game's own physics, and takes the first step of the best one.
What it needs to value a future are a few numbers, and practice finds them. So it is *partly learned*: the search is ours, the numbers come from practice.
No neural network in this first version.
**What it knows:** everything the game knows (floor, coins, moving parts, exact physics). It does **not** see the picture. A player at home sees only the picture, so this is
not a fair race against people, and the video has to say so.
What it does: only what a player can do, tilting the floor within the game's limit. No camera tricks, no slow motion, no second chances.

## Levels
`devtools/neverball/levels.py`: 7 packs, 165 levels (the pack "misc" holds the makers' test levels and is left out). In every pack the fifth with the smallest sha256 is the final
test: **33 levels, never loaded before the final**, not even to look at them. 132 levels are for practice.
What I had already read when I made the split: the names, time limits, coins needed, and whether a level has moving parts or teleporters, for all levels.

## The one final test
Each of the 33 final levels, 3 tries with different random numbers, the level's own time limit. A level counts as **done** when at least 2 of its 3 tries reach the goal.
On the same levels, same tries: the **straight** player. It follows the same route to the coins and the goal at a calm speed and brakes, but does not look ahead. (Changed during practice, before the final, to make the comparison **stronger**: the first version always tilted fully and finished none of the 132 practice levels.)

**PASS** needs both:
1. at least **17 of 33** levels done;
2. at least **twice as many** levels done as the straight player.

The program and its numbers are frozen (sha256 written here and pushed) before the final. The final runs once. The result is written down whatever it is.
Before spending it: at least 60 % of the practice levels must be done under the same counting.

Also reported, not part of the rule: how long one decision takes compared with the real time of the game.

## Practice log (2027-01-02, practice levels only)

| Version | What changed | Result |
|---|---|---|
| 2 | finer map, walls are not gaps, remembers where it got stuck | 43 of the first 61 levels |
| 6 | the tilt was **mirrored**; its own "brake" sped the ball up. Found because the simple player finished almost nothing | 47 of the first 59 |
| 9 | teleporters, lifts, moving platforms, low steps, steep sides, calm steering, fixed camera | 47 of the first 61; easy pack 20 of 20 |
| 18 | run-ups: rolls back on a straight line, then full speed up the ramp; coins it cannot reach are left for later | bench of 24 short levels: 17 |
| 20 | calm 1 instead of 3 (bench 17 against 14 and 15), calm again after the ramp | stopped early: 14 of the first 40 in the hard packs |
| 25 | the tested plan was not always the played plan (random numbers drawn twice by MIN/MAX): fixed; leaves a switch as soon as it is pressed | **70 of 131** (one level stopped by hand after 34 minutes, counted as not done): 53 %, **below the 80 needed, so no final yet**. In 19 of the misses the goal was open and not reached |
| 26 | waits for moving bridges; notices when it stays around one place for 15 s | 0 of the 8 slowest missed levels, stopped |
| 29 | the ball parked half a metre in front of an open goal or a switch: a **gate** stands on it, and another switch opens that gate. It now checks the physics for blocks standing on goals and switches, goes to a free switch first, and the last half metre to a switch is worth the steering | 2 more of 54 retested missed levels (hard/nostairs, mym/loop1): at best 72 of 132; the finished ones were not played again |

The simple player (same route, calm speed, brakes, no looking ahead) finishes 18 of 132 at its best speed, 1.5.

Lessons: compare with a simple player early (it uncovered the mirrored tilt). Draw the map and the rolled path as a picture (`mapview.py`): most mistakes were visible at once.
A faster copy of the collision code (`faster.py`) gives the same results step for step, about 8 times faster on simple levels.

Tools: `build.sh`, `practice.py`, `bench.py`, `mapview.py`; film: `film.py` + `film.sh` (replays a recorded run in the real game, 60 pictures a second).

## Paused (2027-01-02)

At best 72 of 132 practice levels, 80 are needed. **The bar stays, the final was not spent, no final level was loaded, no video.**
What is missing has many separate causes: a goal high up that needs a jump (fwp/ramps, mym2/bigball, mym2/updown), walls to ride along
(mym/circuit2), loops (mym2/sonic), swinging over a valley (tones/hotwheels, tones/swoop), lifts with a rhythm (fwp/cargo, fwp/discs), and too little time in
levels with 100 coins. Where to go on: plans that build up speed over 3-5 s, and a map that learns from where the ball has really been.
