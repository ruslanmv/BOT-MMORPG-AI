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
