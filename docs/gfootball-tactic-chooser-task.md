# Google Research Football: a network that chooses the tactic (rule written 2026-12-29, before any training)

**Owner (through the Studio, 2026-12-29):** "Yes try" the simpler version: every 1.5 s a network chooses one of the
planner's five settings of v6, and v6 does the moves. Value check passed first (`docs/gfootball-planner-net-task.md`):
the best setting keeps +0.24 ± 0.045 of value with dice it never saw; no fixed setting beats plain v6.

## Player (said honestly: **hybrid**)

- Every 15 steps a small network reads the game's 125 numbers and predicts the **value of each of the five settings**
  (with the ball: default, careless, careful, shoot earlier, pass more; without: default, no lead, long lead,
  goal-side, slide). It switches away from the default only if the best predicted value is more than a margin above
  the default's. v6 plays every step with the chosen setting. No saved games, no planner at play time.
- **Training data:** v6 (with the chooser's earlier versions later, if useful) plays practice matches; at every 5th
  moment each setting is tried with 8 new dice from the saved state; the 5 mean values are the targets.
- The margin is chosen on validation round A only, from {0, 0.1, 0.2, 0.3}.

## Seeds

- Never used here: everything listed in `docs/gfootball-planner-net-task.md`, its validation 3101-3140, 20000-20299.
- **Training:** 20300-21999.
- **Validation:** round A 3141-3160, round B 3161-3180 (medium and hard).
- **Final, once, after the chooser is frozen (sha256 written here first):** seeds **8101-8120**, easy, medium and hard,
  for the chooser AND for plain v6 on the same matches: 120 matches.

## Pass rule (pre-declared, whole numbers)

1. Runnable only if: at least **14 of 20 wins vs easy** AND total goal difference **above 0 vs medium**.
2. **"Better than its teacher v6?"**: total goal difference over the 40 medium + hard matches **at least 10 more** than
   v6's on the same matches. Reported whatever it says.
3. It goes to the final only if it beats plain v6 on **both** validation rounds (medium + hard goal difference).
   Otherwise it stops before the final, as written here.

**No verdict** unless all 120 final matches ran once without an error.

## Training log (training seeds 20300-21999 only)

- Value data (`tactic.py collect`): every 30 steps of a plain v6 match, each of the 5 settings tried with 8 new dice.
  About 95 moments per match, 45 minutes of one core per match.
- **Trial after 8 matches (764 moments):** held-out by whole matches (2 matches, 194 moments), the network's choice
  is worse than plain v6 at every margin (two training seeds: -0.08 to 0.00; best possible with perfect knowledge of the
  8-dice values: +0.35). Too little data for a small, noisy signal; collection continues to 24 matches before deciding.
