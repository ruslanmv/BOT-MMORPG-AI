# The mathematics: can an AI play a game by itself?

Asked by the owner on 2026-12-29: first the mathematics, then the algorithms. Every number of ours comes from
`devtools/open_world/solvable.py` (`report` and `proof`) and `docs/open-world-results/map-practice-falls.jsonl`.

## The answer
**Not for every game with a guarantee. Yes for a given game and a given goal, when five conditions hold.** For our marker walk the goal is
solvable: all 20 practice places have a safe way, the longest takes 46 of the 120 seconds. She fails because she does not know the ground.

## The model
The game is a machine with a hidden state `s`. She presses `a`, the machine moves, she gets a picture `o`:

    s' = f(s, a, w)     o = h(s)     goal: s in G before time T, without dying

`f` is fixed. `w` is what we cannot foresee: monsters that roll dice, other players, a late key press. When `w` is small the game is
**deterministic, but only partly seen**. All her doubt is then about *where things are*, not about what a key does. Doubt of that kind
only shrinks: a wall met once is still there next time. **That is the structure to use: remember, never learn the same thing twice.**

In general (any game, best possible play) planning with hidden state is out of reach for computers; textbooks call it PSPACE-hard for a fixed
time and undecidable without one. We do not need the best play. We need *arriving often enough*, and that is far easier.

## When it is solvable
**Claim.** An explorer that (1) believes unknown ground is free, (2) walks the shortest way over it, (3) writes down every obstacle it meets
and plans again, arrives whenever a way exists, **if**

| | Condition | In our walk |
|---|---|---|
| C1 | the area is finite | yes |
| C2 | every step can be taken back (nothing is final) | **no: falls** |
| C3 | she knows where she is, better than the width of a way | mostly: the marker's direction and metres correct her |
| C4 | she notices when a step failed | yes since the proof of getting on, slow at walls |
| C5 | there is time for the detours | yes when few walls are missed: 46 s of 120 s for the way itself |

**Why:** each failed plan writes down at least one new obstacle. There are finitely many, so finitely many plans fail. After that the plan is right.
**Why C2 is needed:** two ways look the same and one ends in a hole. No program can do better than 1 in 2. Thinking more does not help,
only *seeing the hole*, *getting out of it*, or *starting again and remembering*.

**Proof by example** (300 random worlds with walls and holes, each with a safe way):

| Holes she sees beforehand | New starts that remember | Arrived |
|---|---|---|
| 0 % | none | 1 % |
| 70 % | none | 22 % |
| 95 % | none | 76 % |
| 100 % | none | **100 %** |
| 0 % | 3 | 25 % |
| 70 % | 3 | **87 %** |
| 0 % | no limit | **100 %** |

Good eyes *and* a few new starts beat much better eyes alone. (These worlds have far more holes than ours. They show the shape, not our score.)

## What our own runs say (60 runs, 3 rounds, map without eyes)
She fell more than 3 m within a second in 43 % of the runs. After a fall she arrived in 15 %, without one in 50 %.

| If only this changed | Expected arrivals of 20 (range) |
|---|---|
| nothing | 7.0 (4.7-9.3) |
| she sees 70 % of the edges | 9.1 (6.6-11.4) |
| she gets out of half the holes | 10.0 (8.5-11.5) |
| she never falls | 10.0 (7.2-12.6) |
| sees 70 %, out of half, and half as many runs lost to walls | 14.4 (13.1-15.5) |
| never falls, and half as many runs lost to walls | 15.0 (13.6-16.3) |

- **Edges alone cannot reach 14 of 20.** Walls lose as many runs as falls. Both must improve; the new eyes learn both.
- To pass the final (15 of 20) four times in five she needs an 80 % chance at each place. Today it is 35 %, and passing would be pure luck (0.03 %).
- 13 of 20 places were reached at least once; if only luck decided it would be about 14.5. So a few places are really hard, not unlucky.

**Limits of these numbers:** the table assumes that a run without its fall goes like the other runs without a fall. Long failed runs have more
time to fall, so falls look a little worse than they are. The three rounds use the same places and three slightly different versions.

## What changes in the algorithms
1. **Weigh the eyes, don't obey them.** One look that says "closed" raises the odds about 10 times (found 72 %, false alarm 7 %), one that says
   "open" lowers them to 0.3. Add these up per place on the map instead of a fixed warning. Looks a moment apart are alike, so they count less.
2. **Plan for arriving, not for the shortest way.** Cost of a step = its time + (chance of an edge there) x (what a fall costs).
3. **Prefer ground she can take back.** A drop is a one-way door: only when no other way is left.
4. **Turn a fall back into a detour:** the pit search (#503). In games with fast travel, a teleport is the new start of the claim above.
5. **Keep the map between tries.** Not allowed in our final (one try), but right for real games, whose land never changes. Its own test, its own rule.
6. **Long missions: check and try again.** Ten steps at 90 % each succeed in 35 %. With a check after each step and one more try: 90 %.
7. **Teach from her own mistakes.** A copy of a teacher sees only the teacher's places; its errors add up along the way. That fits our
   walking student's 0 of 10. Correcting her where *she* goes (DAgger) is the known remedy.

## First thing the mathematics found (2026-12-29)
Condition C2 says: seeing the holes must be enough. So we gave her **perfect** eyes in 16 made-up worlds (`eyes_practice.py`). She still fell
in 12. The fault was not in the eyes but between seeing and walking: she cut corners through places marked closed, and ran on while turning.

| Perfect eyes, same 16 worlds (used while repairing) | Arrived | Fell |
|---|---|---|
| before | 4 | 12 |
| marked places block the straight line, turn first beside them | 10 | 6 |
| and remember which directions were closed just now | **14** | **0** |

With eyes that err like hers (72 % found, 7 % false alarms) this repair alone gave little: 29 instead of 27 of 61 worlds, 18 without eyes.
Then what counts is *how sure* the eyes are, and that a missed edge costs the run but a false alarm only seconds. First look, 24 worlds: 12
arrivals when she obeys yes or no, 15 when she adds up the certainty and is careful. Too few to call it better, so the version was frozen and played in
160 new worlds (seeds 500-659, `open-world-results/eyes-practice-500-659.jsonl`):

| Eyes that err like hers | Arrived of 160 | Fell |
|---|---|---|
| no eyes | 51 | 109 |
| obeys each look (before) | 57 | 103 |
| repaired, adds up yes and no | 65 | 79 |
| **repaired, adds up how sure the eyes are, careful** | **111** | **48** |

In 62 worlds only the new version arrived, in 8 only the old one: not luck. **Limits:** made-up worlds, more holes than Luanti, and the
certainty of the eyes is drawn from a clean bell curve. Real eyes can be sure and wrong. The practice places in the game decide.

## Physics as structure (idea of 2026-12-29, rule written before the experiment)
**The idea:** learn only what physics does not say already. The picture gives a few quantities (how far, how deep), fixed rules do the rest.

**Already in the walker:** her walking speed, the marker's direction and metres, turning. None of that is learned. The eyes are the part that is.

**What today adds in its favour:** "closed within 4 m" does not say *where*. That was one half of the bug above. A distance says it.

**What must be kept in mind:** the picture still has to be read, and that is the hard part, so few numbers in the state do not by themselves mean
few pictures. Game physics is not real physics: gliding, climbing, sprinting and fall damage differ, so constants are *measured per game*.
Mirrored pictures help, but are not worth as much as new ones. In Luanti she walks at one speed, so time to contact is distance / 4 m/s,
the same information; its advantage would show between games.

**Experiment** (`outdoor_obstacles/physics_eyes.py`): the same pictures, network and 500 steps, two seeds. One is asked "closed?", the other "closed within
1, 2, 3, 4.5 m?". Training on 4, 8, 16 and 32 worlds (from 21161). Exam once, 48 worlds (21001-21048) that neither saw: "is this way closed?".
**Passed:** with 8 worlds, asking for metres gives at least 0.01 AUC more, above zero in at least 95 % of 500 draws of whole worlds.
Also written down: is it with half the worlds as good as the other with all? **Not passed:** then the distance may still help the map,
but it does not make learning cheaper, and we say so.

**Result, 2026-12-29: not passed.** AUC on the 48 exam worlds (28,777 answers), mean of two seeds:

| Training worlds | asked "closed?" | asked for metres | difference |
|---|---|---|---|
| 4 | 0.850 | 0.847 | -0.004 |
| 8 | 0.882 | 0.879 | -0.003 |
| 16 | 0.895 | 0.889 | -0.006 |
| 32 | 0.898 | 0.890 | -0.008 |

Metres were never better, and half the worlds were never enough. The PC found no gain in Genshin pictures either. So the eyes are asked "closed?";
distance, speed and time stay where they are known: on the map and in the planning. Also seen: from 16 to 32 worlds, with the same 500 steps,
hardly anything was gained.

The design that follows from this page: [autonomous-model-design.md](autonomous-model-design.md).

## Where the mathematics gives no promise
Other thinking players (`w` works against her), rules she does not know, goals she cannot recognise in the picture, and a new game without any
practice. There we can only measure.

## How we will know that the mathematics is right
It must predict, not explain afterwards. Written down now: with the pit search alone the two practice rounds should give **7 to 11 of 20 on
average**. With eyes that find 70 % and the pit search: **about 11 to 15**. Results outside these ranges mean that the model misses something.

## Sources
Opened: [Bonet, Deterministic POMDPs Revisited](https://arxiv.org/abs/1205.2659) and
[Ross, Gordon, Bagnell, DAgger](https://arxiv.org/abs/1011.0686) (abstracts only). From memory, not opened today: Papadimitriou and Tsitsiklis 1987 and
Madani, Hanks, Condon 1999 (hardness), Koenig, Tovey, Smirnov 2003 (planning in unknown terrain).
