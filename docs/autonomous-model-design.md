# Design: an AI that plays by itself, with mathematics and physics

2026-12-29, asked by the owner. Builds on [the mathematics](math-autonomous-play.md). A design and a way to test it, not a promise.

## The idea in one line
**Calculate what is known, remember what was met, learn only what is left: reading the picture.**

## The model
| Part | Question | Where the answer comes from | Learned? |
|---|---|---|---|
| **1. Eyes** | what is ahead, how far, how sure? | small picture network | **yes** |
| **2. Body** | where am I after this key? | physics with numbers *measured in this game* | no, 6 numbers |
| **3. Map** | what did I meet, how sure am I? | odds added up for each place | no |
| **4. Checker** | is this step safe? | rule: chance of an edge x cost of a fall | no, 1 limit |
| **5. Planner** | which way arrives most likely in time? | search on the map | no |
| **6. Mission** | what is the next goal, did it work? | steps with a check after each | rules first |
| **7. Teacher** | where was I wrong? | body and map say what should have happened, the picture gets that answer | makes new lessons |

One round, about 10 times a second: eyes -> map -> planner proposes -> **checker says yes or no** -> body predicts -> keys -> compare.
Prediction and reality differ: blocked, slipped or fell. That difference is written on the map and becomes a lesson. So she can learn from her
own walks without anybody labelling pictures.

**As formulas.** Place: `x' = x + v(keys, ground) dt + e`, where only `e` is unknown. Belief of a cell: `L = L0 + sum(log p(look|closed)/p(look|open))`.
Way: the smallest `time / T + sum(-log(1 - p_fall))`, which is the way with the best chance to arrive in time.

## Physics: measure first, never assume
Game physics is made by people. Before the first walk in a new game, five tests of about a minute give the body its numbers:

| Test | Number |
|---|---|
| hold W on flat ground, read the metres | walking speed (and sprint) |
| turn once round | degrees for each mouse step |
| walk against steps of rising height | the highest step she climbs |
| jump forward | jump length, a gap she may cross |
| fall from known heights, in a test world | fall speed, and the depth that hurts |

Luanti has most of these. In real games the last test is replaced by a careful guess (3 m), never tried out with a player's character.

## Is it feasible? Calculate before building
**The failure budget.** Chances multiply, so failures add up: `-log(P) = sum of all causes`. For the marker walk (`solvable.py budget`):

| | Amount |
|---|---|
| failing "costs" today (35 % arrive) | 1.05 |
| ... runs with a fall | 0.59 |
| ... runs without: walls, water, time | 0.46 |
| **allowed for an 80 % chance** | **0.22** |

**She must avoid about 4 of 5 of today's failures.** Falls alone are not enough, walls alone neither. A mission of 10 such steps needs 97.8 % for each step,
or a check and a second try after each.

**Go or stop.** A game goes on only when each gate holds. The first that fails names the work to do:

| Gate | Question | Limit | Marker walk today |
|---|---|---|---|
| G1 Possible | is there a safe way within half the time? | 95 % of places | **yes:** 20 of 20 |
| G2 Body | is her own place right after 10 s without a landmark? | error under half a way's width (1 m) | not measured alone |
| G3 Eyes | are closed ways and edges seen? | 70 % found, 10 % false alarms | 72 % and 71 % on the choosing worlds, check not played |
| G4 With perfect eyes | does the rest work? | 85 % arrive in made-up worlds | **14 of 16**, on worlds used for repairing |
| G5 With her own eyes | does it work together? | 14 of 20 practice places, two rounds | 7 of 20 without eyes |
| G6 Final | new worlds, once | 15 of 20, 6 more than the simple player | not allowed yet |

G4 was the missing question: it separates "sees badly" from "acts badly", and found the bug of today within an hour.

Fits for the body numbers must be robust: the football study (branch `autonomy-math`, `docs/autonomy-math.md`) saw one impossible speed, after the game
had moved the ball, spoil a law's constant (3.8 to 5.1 m error). So: the median, and impossible jumps thrown out.

## What is cheaper this way, and what is not
Parts 2 to 6 have no training and few numbers, so they move to a new game in days. The eyes must learn each game's look; Luanti-only eyes reached
AUC 0.90 on Genshin pictures, not enough alone. Whether asking for metres makes the eyes cheaper is being tested. Free recordings of people did not help.

## Order of work
1. Check of the eyes (G3), then practice with eyes, pit search and the new checker (G5).
2. Eyes that say metres, if the experiment passes or the map profits from it.
3. G2 measured alone; the five body tests as one program for any game.
4. Part 7: lessons from her own walks. Kept only if new eyes beat the old ones in worlds neither saw.
5. The same parts in Veloren, with G1 to G6 written before the first run. What moves over and what does not is the real test of the idea.
6. Missions of several steps, after G6.

Stop rule: two failed tries with the same idea, then another idea. Genshin stays offline until the owner says otherwise.

## A small experiment: does it really help? (rule written before the run)
`devtools/open_world/physics_test.py`, made-up worlds with holes, walls, harmless shadows and new colours in each world; pictures of 40 x 20 points.
Three players learn from the **same pictures** with the same small network and the same number of steps:
- **keys**: picture and direction of the marker -> which way to go, copied from a teacher who knows the whole map. Usual imitation, no physics, no memory.
- **physics**: picture -> metres to something closed. A fixed rule walks the freest way near the marker. No memory.
- **full**: the same eyes, plus body, map and checker (parts 2 to 5 above).

Ceilings on 20 trial worlds with perfect answers instead of a network: keys 18, physics 9, full 20.
Exam: 300, 1,000 and 3,000 lessons, three trainings each, 40 worlds (9000-9039) never used before, played once.
**It helps if** `full` arrives in at least 20 of 100 more runs than `keys` with 1,000 lessons, in at least 95 % of 2,000 draws of the worlds more than
zero, and is not worse with 3,000. Expected: yes with 1,000 and 3,000; no with 300, because the eyes then find only a quarter; `physics` alone loses.

### Result (2026-12-29, run once): it helps, just over the line
120 runs for each player and size (rows on Hugging Face: `docs/open-world-results/physics-small.jsonl`; `physics_verdict.py`). Arrived:

| Lessons | keys | physics | full | full more than keys, of 100 |
|---|---|---|---|---|
| 300 | 17 | 17 | **38** | 17.5 |
| 1,000 | 19 | 28 | **43** | **20.0** (limit 20; above zero in 99.9 %) |
| 3,000 | 8 | 30 | **44** | 30.0 |

- About twice as many arrivals from the same pictures, and more already with 300 lessons. My expectation "not with 300" was wrong.
- **`full` still falls in 63 % of its runs** (keys 36 %, which instead gets stuck: about half are "too late"). It walks further, and meets more holes.
- With perfect answers `full` arrived in 20 of 20 trial worlds. So what is missing is the seeing, not the rules. More lessons (1,000 to 3,000) hardly helped
  these tiny eyes on 40 x 20 points.
- What it does not show: which part gives most (memory, checker or metres), whether a larger copying network with memory would do better, or
  anything about a real game. The copier learns from a teacher who sees more than the picture shows.
