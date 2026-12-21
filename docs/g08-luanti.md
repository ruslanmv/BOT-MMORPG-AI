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

## Result (2026-12-19): FAIL (sand criterion), v2 not published

v2 = `luanti-look-g08` (job `job_36ad4dea2e7b`; dataset renamed because `luanti-look-v2` was taken
by an earlier rejected try). Trained on worlds 101-106, 121-128, 131-146. Scored with v1 on the
same 900 pictures of new worlds 211-214 (`docs/g08-results/`):

| | v1 | v2 |
|---|---|---|
| Right | 528 / 900 (58.7%) | **580 / 900 (64.4%)** |
| Macro-F1 | 0.467 | **0.537** (+0.069) |
| sky / ground / water | 0.75 / 0.69 / 0.92 | 0.79 / 0.69 / 0.92 |
| tree | 0.21 | **0.30** |
| leaves | 0.36 | **0.60** |
| stone | 0.33 | **0.47** |
| sand | 0.00 | **0.00** |
| Always "ground" | 41.9% (macro-F1 0.08) | |

Rule: gate ✅ (0.595 vs 0.056 baseline), macro-F1 +0.05 ✅ (+0.069), tree ≥ 0.25 ✅ (0.30),
**sand ≥ 0.25 ❌ (0.00)**. **FAIL**, so v2 is not proposed for publishing.

Honest note: the test worlds 211-214 contain **1 sand picture out of 900**, so this test could
not measure sand at all; my rule did not check that the test worlds had enough sand. The rule is
not changed after the fact. v2 is clearly better than v1 on everything that was measurable.
Next try (new rule written first): choose desert-rich test worlds by checking their truth
counts **before** training (e.g. at least 40 sand pictures), and record desert-biased training
worlds; then judge v2 again on that new set.

## Retry with a fair test set (written before the new test worlds are chosen, 2026-12-19)
The models are **not** retrained or changed: v1 (`job_0228dd8fd08d`) and v2
(`job_36ad4dea2e7b`) are judged again on a new test set that can actually measure sand.
- Candidate worlds 301-320 are scanned (60 pictures each). The 4 test worlds are chosen
  **only by truth counts** (most sand, with trees too), never by any model score.
- Those 4 worlds are recorded at 300 pictures each (`mt-test3`). Before scoring, the set must
  hold **at least 40 sand and 40 tree pictures**; if not, the retry is reported as "not
  measurable" and nothing is scored.
- Same criteria as before: v2 passed the gate; v2 macro-F1 ≥ v1 + 0.05; v2 F1 ≥ 0.25 for sand
  and for tree. Scored once; mt-test3 is never used for training or tuning.

### Retry result (2026-12-19): not measurable, nothing scored
Scan of worlds 301-320 (60 pictures each): sand is rare everywhere (at most 3 of 60; 15 of 20
worlds had none). Chosen by truth counts only: 302, 318 (3 sand each), 311, 312 (2 each).
Recorded at 300 pictures each (`mt-test3-*`): **33 sand** (302: 19, 312: 10, 318: 2, 311: 2) and
56 tree pictures. 33 < 40, so by the rule written before recording the retry is **not
measurable** and neither model was scored on it.

What this tells us: with the default Ethereal map generator and random camera spots, deserts
are too rare to test sand fairly. Next step (owner's call, new rule first): either drop "sand"
as a class (merge it into "ground", like snow was dropped), or make a recorder option that
teleports the camera into desert biomes for both training and testing.
