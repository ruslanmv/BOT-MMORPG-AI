# Never fall to death: the edge of a mountain or a rock (owner, 2026-12-28)

"Once the character is close to the edge of a mountain or rock, develop a mechanism that avoids falling down, if it knows that it can fall and die."

The small map shows no heights, so no single sign is enough. Four layers, each works alone:

| # | Layer | How | State |
|---|---|---|---|
| 1 | **See the edge before the step** | from the picture: does the ground fall away on the way left, ahead, right? Trained where the truth is known (Luanti land), then on the game | this folder; recording started |
| 2 | **Careful near an edge** | an edge that way: this way is closed, like a wall; no sprint, no jump, no step sideways or backwards near it, short steps; in a fight or fleeing too | BOT, after 1 has passed |
| 3 | **Falling already: open the glider** | the picture runs upwards and the small map stands still: jump key once, check for the gliding keys, steer to known ground, land | needs pictures of a fall and of gliding (PC); fits any game with a glider, else skip |
| 4 | **Remember** | where she fell, or lost health with no enemy near: that spot and that way are closed for ever, kept with the map | easy, BOT's `memory.py` |

**In Genshin** falling costs a share of the whole health that grows with height and speed; the glider or water prevents it ([wiki](https://genshin-impact.fandom.com/wiki/Fall_Damage)).

**A danger in today's program, to be checked:** whenever the walking keys are not seen, `drive_explore.py` presses X ("let go"). High on a wall, X makes her fall, and nobody looks how high she is. Low on a rock it is right.
Proposed: X only within the first seconds of a climb (she cannot be high yet; how fast she climbs must be measured), later climb down with S, or X and at once layer 3.

## Rule for layer 1, written before training (2026-12-28)
Worlds: training 66001-66040, choosing 66041-66050, **test 66101-66112, once**. An edge = the ground falls 5 metres or more within 2 metres. Counted for each of the three ways; edges 6 to 9 metres away are neither right nor wrong.
1. At least 80 % of the edges within 6 metres are found, and at least 90 % of those within 3 metres.
2. At most 10 % false alarms on ways without an edge.
3. Clearly better than a guess that never looks at the picture.
A pass means: it works in Luanti, seen through her own eyes. Genshin looks from behind the character: there it only watches until a check on the PC's own pictures has passed. Forests are rare in the training (the height under leaves is not used).

## Labels corrected before any training (2026-12-28)
The owner's review found it: a cliff at 3.5 metres was labelled 2.5 (or 3.0, by the place she stood on). The label looked a metre ahead and gave that place's distance. Now it gives the brink itself; 64 cases from
different places and directions are tested. **Nothing was trained or tested with the wrong labels, the test worlds 66101-66112 had not been recorded.** The 45 worlds recorded until then are not used; all are recorded again, now with the
ground heights, so that a label can be checked without the game. An edge: the ground falls more than a step, and 5 metres or more within the next metre and a half. The rule above stays as it is.

## First training: not good enough, so the test was not played (2026-12-28)
On the choosing worlds 66041-66050, seen through her own eyes: 73 % of the edges within 6 metres found, 82 % within 3 metres, at 7 % false alarms. The rule asks for 80 % and 90 %.

| Edge at | 0-1 m | 1-2 m | 2-3 m | 3-4 m | 4-5 m | 5-6 m |
|---|---|---|---|---|---|---|
| found | 86 % | 74 % | 69 % | 55 % | 44 % | 39 % |

A much larger ready-made depth model (Depth-Anything-V2-Small, frozen, a small head trained on it) stopped at the same place: 73 % and 82 %. So the network is probably not the limit but the picture: through her own eyes the ground at her feet and beside her is hidden.

**Changed before the test:** the pictures are now taken from behind her, looking down 14 to 32 degrees, like in the real game. Where a wall behind her leaves the camera no room, the place is left out (`room()`, from the ground heights, the same for training and test).
**Not changed:** the rule, the worlds, what counts as an edge. The test worlds had been recorded through her own eyes too, but nobody looked at them or judged them; they are recorded again from behind. A pass then says: in Luanti, seen from behind, with room for the camera.

## From behind: much better, still not clear enough (2026-12-28)
Same training worlds, seen from behind her (4 805 pictures for training and choosing, 4 240 edges). On the choosing worlds: 84 % of the edges within 6 metres, 89 % within 3 metres, at 7 % false alarms. The rule asks for 80 % and 90 %: too close to call, so the test is still not played.
The worst misses were compared with the ground heights: the labels are right, she stands on narrow tips there.
**Next, decided before the test:** 40 more training worlds (66051-66090), three nets whose mean decides, aimed at 8 % false alarms on the choosing worlds (the rule allows 10 %). The test is played when the choosing worlds show at least 83 % and 92 %.

## Does it carry over to Veloren? Rule, written before any recording there (2026-12-28, owner: "then try it in Veloren")
Veloren is an open MMORPG with smoother land, grass, weather and a camera further back. `veloren_edges.py` runs on the PC, in our own offline world, with the two programs that are already built there: the headless player tells the
true height of the ground, the picture window is then put on the same spot. An edge means the same as in Luanti. Water is left out (its surface is not told).
- **Worlds:** learning 2801-2803, choosing 2804, **test 2811-2813, once**; up to 120 pictures each, about 6 minutes of recording a world plus making it. First only 2801 as a trial of the recorder.
- **Three nets, same test pictures:** (A) Luanti only, it never saw Veloren; (B) Luanti, then the learning pictures; (C) the learning pictures only.
- **"It carries over by itself":** A tells an edge from none in at least 80 of 100 pairs (area under the curve 0.80).
- **"Luanti gives a head start":** B is at least 0.03 better than C on that number.
- Both answers are written down whatever they are, with edges found and false alarms at the limit set on the choosing world. Neither says that it is safe to steer with: for that the rule of layer 1 holds here too.
- The recorder's logic is tested with a pretend game; it has **not** met the real one yet.

## Frozen for the test (2026-12-28)
Three nets, 80 training worlds. Choosing worlds: 90 % within 6 metres, 92.6 % within 3 metres, 8 % false alarms; above the 83 % and 92 % asked for before. Weights sha256 `f240f48b1d6a74aef6dcc0df7174f4513fe3be5566991e1640ac67a7d236dc40`, limit 0.4815.

## First test: NOT PASSED, by a hair (2026-12-28, played once, `docs/edge-eyes-results/test-1.json`)
| Rule | Asked | Got | |
|---|---|---|---|
| edges within 6 metres found (842) | 80 % | 84.9 % | yes |
| edges within 3 metres found (505) | 90 % | 91.1 % | yes |
| false alarms (2 595 ways without an edge) | at most 10 % | **10.1 %** | **no** |
| better than not looking (0.51) | +0.1 | 0.94 | yes |

The rule stays. Why: the alarm limit was aimed at 8 % on only ten choosing worlds, and worlds differ a lot (6 % to 26 % in the test). That was my choice and too close.
**What a false alarm is, looked at on the choosing worlds:** in 52 % of them ground 5 metres or more lower lies within 6 metres and 20 degrees beside that way (in quiet ways: 4 %). So about half are near misses and would only make her walk a little wider.

**Second attempt, written before it is recorded:** training also with 66151-66180, choosing with 66041-66050 and 66181-66190, limit aimed at **7 %**, again three nets. **New test worlds 66201-66216, once, same rule.** They are played only if the twenty choosing worlds show at least 83 % and 92 % at that limit. The worlds 66101-66112 are used up.

## Second attempt: the test was not played (2026-12-28)
110 training worlds, three nets, twenty choosing worlds, 7 % false alarms: 84.1 % within 6 metres, **89.8 % within 3 metres**. The condition was 83 % and 92 %, so the worlds 66201-66216 stay unseen. More worlds of the same kind did not help any more.
**Tried next, on the choosing worlds only:** the frozen depth model (Depth-Anything-V2-Small, Apache-2.0) with a small trained head. Alone 77 % and 84 %; mixed with the three nets at best 84.6 % and 90.4 % (share 0.3), at 7 % false alarms. No real gain, not used.
**Layer 1 stops here in Luanti: not passed.** More made-up practice is not the way now; what is missing is pictures from other games. Weights of the second attempt: sha256 `94608a90a76a0f889a830445d7bfcf71f6c1daee90683bef66f598e9ab09a5ef` (private backup). Next: the Veloren question above.
A warning from the same family: the obstacle eyes did not help in the game either (one complete pair on the PC, 2026-12-28: 21 climbs with them, 6 without; BOT keeps them off). **Corrected the same day:** I had written "trained in Luanti only".
They were trained on labelled Genshin pictures (`genshin_way_eyes.pt`) and had passed on three Genshin areas kept apart. So pictures from the game are needed, but a pass on pictures is not yet help while walking: a walker who listens to the eyes comes to other places and views.

## The scripts, for the next session
| Script | For |
|---|---|
| `luanti_edges.py` | records pictures and true labels in Luanti (Xvfb and Luanti as in `luanti_wood`), about 1.5 minutes a world |
| `edge_net.py train / join / test` | trains one net, joins several, plays the one test |
| `checks/run_all.sh` | all of that except the test, for any list of worlds: `PYTHON=.venv/bin/python bash devtools/edge_eyes/checks/run_all.sh <pictures> <weights folder> "66001-66040,66051-66090,66151-66180" "66041-66050,66181-66190"` |
| `checks/mistakes.py` | where it is wrong, the ground around the worst misses, a sheet of pictures; for choosing worlds only |
| `checks/depth_model.py` | is a ready-made depth model better? |
| `veloren_edges.py` | the same pictures and labels from Veloren, on the PC |

**Weights** (private backup, `devtools/backup_models.py restore`): first test `f240f48b1d6a74ae`, second attempt `94608a90a76a0f88`. **Used up:** 66101-66112. **Never recorded for use:** 66201-66216 (were recorded, not looked at, and are gone with the container's memory; the same seeds give the same worlds).
**For a new game:** first ask where the camera stands (this moved the result more than anything: 73 to 84 %), then get true labels from the game itself, keep the ground with the pictures, look at the worst misses before blaming labels or net.
