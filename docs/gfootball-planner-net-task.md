# Google Research Football: a neural network taught by the planner (rule written 2026-12-29, before any training)

**Owner (2026-12-29, through the Studio, then "Start planner version" in this session):** "Train with the planner".
Version 1 (`docs/gfootball-neural-task.md`, published) copied the hand-written v6 and plays about as well as v6
(+44 vs +47 on medium + hard). This version learns from a stronger teacher, to try to go beyond v6.

## Teacher and player (said honestly)

- **Teacher: v6 + the planner** (`devtools/gfootball/football_lab.py`, from the Studio's `devtools/autonomy_math/`).
  Every 1.5 s it saves the exact game state, tries five versions of v6 for 1.5 s on a copy of the game, lets v6 play
  on to 6 s ahead, twice with **new dice** (it cannot know future luck), and keeps the best. Needs the engine with
  `new_dice.patch`. Measured by the Studio on medium practice seeds 661-668: v6 18:3, v6 + planner 70:0. It uses a
  perfect copy of the game including the other team: it is a teacher only, never a player.
- **Player: the same small network as version 1** (125 numbers in, 19 actions out), starting from version 1's frozen
  weights. At play time it is alone: no saved games, no planner, no rules.
- **Stages:** (1) lessons: the teacher plays practice matches, every step is saved (what the player sees, the action
  the teacher took); the network is fine-tuned on them. (2) DAgger with the planner: the network plays, the planner
  says at every step what the teacher would do there. Every stage is saved and backed up privately; raw lessons go to
  the private backup dataset, never into git.

## Seeds

- Never used here: 1-240, 300-999 (v6 and version 1 training), 1001-1003, 2001, 3001-3040 (version 1 validation),
  5001-5020, 7001-7020 (finals), and the Studio's practice seeds 601, 621-623, 641-656, 661-668, 700-712.
- **Training:** 20000-29999.
- **Validation (choosing between stages, two rounds):** round A 3101-3120, round B 3121-3140.
- **Final, once, after the network is frozen (sha256 written here first):** seeds **8001-8020** against easy, medium
  and hard, for this network, for version 1 (frozen `2455bbca…`) and for v6: 180 matches.

## Pass rule (pre-declared, whole numbers)

1. Runnable only if on the final seeds: **at least 14 of 20 wins vs easy**, AND **total goal difference above 0 over 20
   matches vs medium**.
2. **"Beats its teacher v6?"**: its total goal difference over the 40 medium + hard matches is **at least 10 more** than
   v6's on the same matches.
3. **"Better than version 1?"**: the same comparison against version 1 (at least 10 more).
Questions 2 and 3 are reported whatever they say; only rule 1 decides publishing.

**No verdict** unless all 180 final matches ran once without an error (the verdict tool refuses otherwise; tested with
players that do nothing). Two failures with the same idea: change the method. The final is played once.

## Training log (training seeds 20000-29999 only)

**Teacher lessons** (v6 + planner, `planner_teacher.py`, about 15 minutes of one core per match): seeds 20000-20007
on medium and hard, 20000-20003 on easy, 20 matches, 60,020 steps. The teacher won all 20: easy 36:0, medium 68:0,
hard 42:1.

| Stage | Data | Agreement with the teacher (held-out steps) |
|---|---|---|
| p1 lessons | version 1's weights, fine-tuned on the 20 teacher matches (lr 3e-4, 6 epochs) | 82.6 % |

**Check on training seeds 20100-20109 (medium / hard):** p1 lessons 5-3-2 (13:6) / 2-1-7 (6:20), total -7;
version 1 on the same matches 6-2-2 (19:9) / 3-2-5 (11:14), total +7. Copying the planner's matches alone made it worse
(the Studio expected this: copying drifts). Next: DAgger with the planner.
| p2 DAgger round 1 | + 16 matches the p1 network played, the planner labelled (seeds 20010-20017, medium + hard); fine-tuned from version 1 on all planner lessons | 77.8 % |

While labelled, the p1 network played medium 4 won of 8 (9:5), hard 2 of 8 (4:15). Check on 20100-20109: p2 medium
5-3-2 (12:7), hard 4-3-3 (9:9), total +5 (version 1: +7; p1: -7).
| p3 DAgger round 2 | + 16 matches the p2 network played, the planner labelled (seeds 20020-20027) | 75.7 % |

While labelled, the p2 network played medium 2 won of 8 (9:9), hard 0 of 8 (5:12). Check on 20100-20109: p3 medium
5-3-2 (16:5), hard 2-4-4 (9:14), total +6 (version 1: +7).

**Validation rounds (medium / hard; goal difference):**

| Network | Round A (3101-3120) | Round B (3121-3140) | Total |
|---|---|---|---|
| p3 (planner-taught) | 15-3-2 (38:8) / 7-4-9 (18:19): +29 | 11-8-1 (30:16) / 5-6-9 (15:24): +5 | +34 |
| version 1 (copy of v6) | 6-8-6 (19:19) / 12-3-5 (25:14): +11 | 13-3-4 (36:16) / 12-2-6 (29:18): +31 | **+42** |

## Decision (2026-12-29): stopped before any final

Not better than version 1 on two validation rounds (+34 vs +42): stronger on medium in both rounds, weaker on hard in
both. Two rounds of DAgger with the planner did not give a robust gain, so this method stops (two failures with the
same idea). The final seeds 8001-8020 stay unused.

Why it may not work (to test next time, not proven): the planner's choice depends on dice the network cannot see, so
the same picture gets different labels (agreement fell from 82.6 % to 75.7 % as planner data grew), and the planner
changes v6's numbers only about one decision in three. A better next method: let the network choose **which of the
five v6 settings** to use every 1.5 s (the planner's real decision, 5 classes) instead of copying every key press,
with v6 doing the moves: a hybrid, honestly labelled.

## Value check for a tactic chooser (2026-12-29, practice seeds 20200-20203, before any training)

Owner (through the Studio): "Yes try" a simpler version where a network only chooses which of the planner's five v6
settings to use every 1.5 s. First the Studio's suggested check: plain v6 plays; at every 5th planner moment each
setting is tried with 8 dice (set A) and 8 other dice (set B). `devtools/gfootball/value_check.py`.

7 matches (medium 20200, 20201, 20203; hard 20200-20203; one medium match hung and was stopped), 271 moments:

| Moments | Best on A differs from default | Gain of A's best, on A | Same choice, on new dice B |
|---|---|---|---|
| all 271 | 124 | +0.30 | **+0.24 ± 0.045** |
| with the ball 93 | 42 | +0.44 | +0.36 ± 0.11 |
| without the ball 178 | 82 | +0.23 | +0.18 ± 0.04 |
| medium 117 / hard 154 | | | +0.25 ± 0.05 / +0.24 ± 0.07 |

Always using one other setting is never better than plain v6 (on B: -0.06, -0.20, -0.19, -0.31 vs 0). **So most of the
planner's edge is in reading the situation, not in knowing the dice**: a chooser has something real to learn. (Value
units as in `football_lab.value`: 10 per goal, plus ball owner and ball position.)
