# Real falls: find them in the videos, learn from them, later open the glider in time (owner, 2026-12-28)

"Use the private videos for your learning." The night of 2026-12-27/28 was filmed on the PC (about 90 runs of 5 minutes, 57 GB). Luanti could not give us what really makes her fall in the game; these videos can.

1. **Find** (this folder): from the pictures alone, when does she fall? The land near her rushes upwards while the far land stays. No heights are needed, so it fits any game.
2. **Sort**: for every find a small strip of pictures, kept on the PC. A person (or the PC session) says what it was: walked over an edge, let go of a rock, jump, glide, hit by an enemy, something else.
3. **Learn**: the picture one to three seconds before "walked over an edge" is a true picture of an edge ahead, and the walked way without a fall is one without. That is what the cliff eyes are missing.
4. **Live, later**: falling for more than about half a second: jump key once, the glider opens (layer 3 of [`edge_eyes`](../edge_eyes/README.md)). Only after its own test in the game, and BOT builds it in.

## Rule for step 1, written before the finder (2026-12-28)
In Luanti the true height is known. A **fall** = the ground is lost and she drops 5 metres or more in one go, faster than 4 metres a second. Practice worlds 67001-67024, **test worlds 67101-67112, once**.
- At least **90 %** of the falls are found (the find overlaps the fall, or begins at most 0.3 s after its end).
- At most **1 false find in 5 minutes** of walking. Drops of 3 to 5 metres count as neither. The walks have turns, looks up and down, steps and jumps.
- Told as well: how long after the start of the fall it is noticed. For the glider it must be soon; for the videos it does not matter.
A pass means that it may be tried on the videos. How good it is there is counted by looking at every find, and at a number of pieces without one.

**Before the test (2026-12-28):** first try with ten pictures a second: on the choosing worlds only 22 % at the allowed number of false finds; at ten a second the ground is too fast to be followed. The recorder and the finder now use
thirty (95 % found, 2 to 3 false finds in 5 minutes: hops of one or two metres, and the camera jumping before a wall), all worlds are recorded again with the same seeds. The test worlds of the first recording were never looked at.
Then 36 more practice worlds (67025-67060), three nets together, twelve choosing worlds (67019-67024, 67055-67060). **The test is played only if on those at least 92 % are found with at most 0.5 false finds in 5 minutes.**

Everything stays on the PC: only counts leave it.

**Result on the twelve choosing worlds (2026-12-28):** 93 % found with 1.65 false finds in 5 minutes; with at most 0.5 only 80 %. The condition above is not met: the strict test is not played, and **nothing here may open a glider**.
Of the seven false finds looked at, five were real drops of 1 to 6 metres over several steps, two were the camera moving at a wall. The misses are mostly falls of only 5 to 6.5 metres.

### A second rule, for searching the videos only (2026-12-28, written before any test world was opened)
Why another one: in the videos somebody looks at every find, so a false one costs a glance, but a missed fall is a lesson lost. This is looser than the first rule and says nothing about live use.
Limit: the one that finds most with at most 2 false finds in 5 minutes on the choosing worlds. **Test worlds 67101-67112, once: at least 85 % found, at most 3 false finds in 5 minutes.** Afterwards these worlds are used up for the strict rule too.

**Played once, 2026-12-28: passed.** 96.6 % of 145 falls found (85 asked), 1.32 false finds in 5 minutes (3 allowed), noticed 0.5 s after the start ([numbers](../../docs/falls-results/test-videos.json)). By the strict rule it would have failed on the false finds (1 allowed): still nothing for a glider.
Luanti only: how good it is on the game's videos is counted by looking at every find, and at twenty pieces of a minute without one. Weights: `python devtools/backup_models.py restore 8ed6d221055e13e0 .dev-data/falls`.

## On the PC, in this order (after the test has passed and BOT has queued it)
1. `videos.py find` (hours of video: in small steps first, watching the temperatures), 2. `videos.py sheet`, look, `videos.py mark ... edge 3 7`, until none is left, 3. `videos.py count`: how she falls, and how often after letting go of a rock,
4. `lessons.py make`, `sheet`, `drop`: pictures before real edges, 5. `lessons.py check --weights <Luanti cliff eyes>`: do they see the real edges at all? Numbers only.
What follows depends on step 5 and on how many falls there are: enough of them = train on the PC with whole videos kept apart; few = they are the test, and the training stays with Luanti and other land.
The finished eyes are handed over as [`edge_eyes/edge_judge.py`](../edge_eyes/edge_judge.py), watching only.
