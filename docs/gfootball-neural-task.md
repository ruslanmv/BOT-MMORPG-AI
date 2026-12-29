# Google Research Football: a neural network player (rule written 2026-12-29, before any training)

**Owner's wish (2026-12-29):** football played by a neural network, "something more evolved" than the hand-written
v6 (`docs/gfootball-task.md`, PASS 20/20 easy, +27 medium). Video for the Studio only after it passes.

## Player (said honestly)

A small neural network (an MLP, no pictures) reads the game's numbers every step: the 115 numbers of the game's own
`simple115v2` view (players, ball, who has it, game mode) plus the 10 held-key flags; it picks one of the 19 actions.
- **Stage 0, untrained:** random weights (kept as a checkpoint).
- **Stage 1, copy:** learns v6's choices from v6's practice matches.
- **Stage 2, DAgger:** the network plays, v6 says what it would have done, the network learns from its own mistakes.
- **Stage 3, practice (PPO):** reinforcement learning from the goal difference, starting from the copy; easy, then
  medium, then hard. Kept only if it is better than stage 2 on two validation rounds with different seeds.
Every stage is saved and backed up (`devtools/backup_models.py`). If only the copy works, that is the result.
The card will say `learned` (the network alone picks every action; v6 is used only as a teacher during training).

## Seeds

- Used before, never used here: 1-240 (v1-v6 design and check), 1001-1003 and 2001 (picture model, film), 5001-5020
  (v6 final).
- **Training (teacher matches, DAgger, PPO):** 300-999 and 10000-99999.
- **Validation (choosing between stages, two rounds):** round A 3001-3020, round B 3021-3040.
- **Final, once, after the network is frozen (sha256 written here first):** seeds **7001-7020** against easy, medium and
  hard, for the network AND for v6 (same seeds, same levels): 120 matches.

## Pass rule (pre-declared, whole numbers)

The network becomes a 🎮 runnable model only if, on the final seeds:
1. vs **easy**: it wins **at least 14 of 20** matches, AND
2. vs **medium**: its total goal difference over 20 matches is **above 0**.

**Second question, also decided now (for the story, not for publishing):** "Does the network beat its teacher?" = its
total goal difference over the 40 medium and hard matches is **at least 10 more** than v6's on the same 40 matches.
Anything less is reported as "not better than its teacher".

**No verdict** unless all 120 final matches ran once without an error. The verdict tool is checked first with players
that do nothing: they must not pass. Two practice failures with the same idea: change the method.

## Training log (training seeds only)

| Stage | Data | Agreement with v6 (held-out steps) | Check on seeds 500-509 (easy / medium / hard, W-D-L, goals) |
|---|---|---|---|
| teacher v6 | 120 matches, seeds 300-339, all levels | — | (on its own matches: easy 37-2-1, medium 32-7-1, hard 15-12-13, +8) |
| 1 copy | 360,120 steps of v6 | 85.1 % | 7-2-1 (18:9) / 2-6-2 (9:7) / 2-5-3 (8:13) |
| 2 DAgger round 1 | + 60 matches the copy played, v6 labels (seeds 600-619) | 81.8 % | 9-1-0 (28:7) / 5-1-4 (11:10) / 3-2-5 (7:10) |
| 2 DAgger round 2 | + 60 matches (seeds 620-639) | 82.5 % | 7-2-1 (41:7) / 6-3-1 (18:6) / 3-1-6 (8:12) |

While collecting round 1 the copy played easy 13-6-1, medium 3-3-14, hard 1-3-16; round 2's network played easy
18-2-0, medium 7-6-7, hard 2-2-16. Ten matches per level are a rough check only; the stage is chosen on the
validation rounds.
| 2 DAgger round 3 | + 40 matches medium and hard (seeds 640-659) | 83.6 % | 10-0-0 (52:1) / 7-2-1 (26:6) / 4-3-3 (12:11) |
| 3 PPO, try 1 | from round 3; 30 iterations x 4 matches, medium and hard alternating, lr 1e-4, clip 0.1 | — | — |

**Validation round A (seeds 3001-3020; W-D-L, goals):**

| Player | easy | medium | hard |
|---|---|---|---|
| network, DAgger round 3 | 20-0-0 (90:9) | 14-1-5 (44:23) | 6-4-10 (25:29) |
| network, PPO try 1 | 20-0-0 (69:6) | 12-3-5 (31:13) | 3-5-12 (14:30) |
| teacher v6 (reference) | 20-0-0 (87:3) | 14-3-3 (41:12) | 9-6-5 (21:16) |

PPO try 1 made it worse on hard (-16 against -4): not kept. The copy is close to v6 on easy and medium, weaker on hard.
| 2 DAgger round 4 | + 40 matches medium and hard (seeds 660-679) | — | check on seeds 800-819 below |

**Check on training seeds 800-819 (medium / hard):** DAgger round 3: 17-1-2 (46:13) / 6-7-7 (23:25), total +31.
DAgger round 4: 11-7-2 (33:15) / 7-8-5 (29:27), total +20. Round 4 is not better: copying v6 has levelled off.
| 3 PPO, try 2 | from round 3; hard only, 30 iterations x 8 matches, lr 3e-5 | — | seeds 800-819: medium 12-5-3 (43:20), hard 6-7-7 (21:20), total +24 vs round 3's +31 |

**PPO stopped after two tries** (try 1 worse on hard, try 2 not better than its start): two failures with the same idea.
The final network comes from stage 2.

**Choice of the final network (written before running it):** DAgger round 3 or round 4, whichever has the larger total
goal difference over medium + hard on validation rounds A and B together (80 matches each). Tie: round 3 (fewer data).

**Validation rounds, medium + hard goal difference (80 matches each network):**

| Network | Round A (3001-3020) | Round B (3021-3040) | Total |
|---|---|---|---|
| DAgger round 3 | medium 14-1-5 (44:23), hard 6-4-10 (25:29): +17 | medium 14-2-4 (33:16), hard 7-5-8 (33:28): +22 | +39 |
| DAgger round 4 | medium 16-3-1 (47:10), hard 7-6-7 (16:17): +36 | medium 13-3-4 (36:20), hard 8-8-4 (16:13): +19 | **+55** |

Chosen by the rule above: **DAgger round 4**.

## Freeze (2026-12-29, before the final)

- network `stage2-dagger4.pt` sha256 `2455bbca6bf00df9439831df8e45f0c5cb92422171059aeb54d7eac71985b285` (backed up privately)
- player code `devtools/gfootball/neural.py` sha256 `f676d8b2b340f8b9b45ed60ad6cceff2b36919270a0ef0d991e6fc860eca36da`
- teacher v6 `devtools/gfootball/agent_v6.py` sha256 `69dda4785b9fa9a9fbd73c43467282affdc2dfbd4fd14e3689456bd77d2135f8` (unchanged since its own final)

Final, once: `neural.py final --net stage2-dagger4.pt --sha256 <above>` and v6 with `duel.py --agent agent_v6`, seeds
7001-7020, easy, medium and hard.

## Final result (2026-12-29, played once): PASS; not better than its teacher

Seeds 7001-7020, the frozen network and v6 on the same matches (fingerprints checked again after the run: unchanged).

| Level | Network (learned) | Teacher v6 (hand-written) |
|---|---|---|
| easy | **19 won, 0 drawn, 1 lost** (88 : 6) | 20-0-0 (93 : 3) |
| medium | **14-3-3, +33** (49 : 16) | 16-3-1, +40 (53 : 13) |
| hard | **10-6-4, +11** (27 : 16) | 9-7-4, +7 (25 : 18) |

- Pass rule: 19 ≥ 14 wins vs easy ✅, +33 > 0 vs medium ✅ → **PASS**.
- "Beats its teacher?" needs medium + hard goal difference at least 10 more than v6: **+44 vs +47 → no.** It was a
  little better on hard (+11 vs +7) and a little worse on medium.
- Honest summary: a neural network that only copied v6 and then learned from its own mistakes (DAgger) plays about as
  well as its teacher on new matches. Practice by reward (PPO, two tries) did not make it better; stopped.

Saved matches: `docs/gfootball-neural-results/final-network.jsonl`, `final-v6.jsonl`. Stages 0-3 are backed up
privately (`devtools/backup_models.py`).
