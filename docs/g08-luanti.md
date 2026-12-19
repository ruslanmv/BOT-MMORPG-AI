# G08 — Luanti: fix the weak classes (written before training, 2026-12-19)

Model: "what am I looking at" (`devtools/sim_games/mt_run.py`, minetest 5.6.1 + Ethereal;
truth = the node under the crosshair). v1 (`luanti-look-v1`) scored 376/713 (53%) on test
worlds 201-203, but sand (F1 0.06) and tree (F1 0.12) were weak: the training data had
only 60 sand and 90 tree pictures.

## Data for v2
- Train: worlds 101-106 (`mt-train`, `mt-train2`), 121-128 (`mt-train3`, recorded earlier,
  not used by v1) and **131-146** (`mt-train4`, new). Snow stays dropped, as in v1.
- **Fresh test: new worlds 211-214** (`mt-test2`), never seen by any model. Worlds 201-203
  were already used for v1's score, so they are not used to choose v2.

## Pass rule (pre-declared)
On worlds 211-214, scoring v1 and v2 on the same pictures (only pictures with a clear truth):
1. v2 passes AutoTeach's normal gate (beats baseline and the previous accepted model), AND
2. v2's macro-F1 is at least **0.05 higher** than v1's, AND
3. v2's F1 is at least **0.25 for sand and for tree**.

If v2 fails, it is not published and the result is written here. No publishing overnight in
any case: publishing and the public/dev choice stay with the owner.
