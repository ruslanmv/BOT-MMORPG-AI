# ViZDoom play task (tier B, hybrid) — rule written before any run

**Game:** ViZDoom `defend_the_center` (engine MIT, Freedoom art BSD; free, offline). The player stands in the middle
of a round room; monsters come from all sides; 26 bullets; the episode ends at death or after 2,100 tics.

**Players** (each step = 2 game tics, buttons TURN_LEFT / TURN_RIGHT / ATTACK):
- `hybrid`: the published watch model `ruslanmv/autoteach-vizdoom-monster` (97% on new games) looks at the
  320x240 picture and says where the nearest monster is; a fixed rule turns that into a move:
  `left` → turn left, `right` → turn right, `center` → shoot, `none` → turn left (search).
- `random`: a random button each step.
- `spin`: always turn right and shoot (a simple scripted baseline).

**Metric:** monsters killed in the episode (game variable KILLCOUNT).

**Pass rule (pre-declared, 2026-12-21):** over 20 final episodes (seeds 1000–1019, run once),
hybrid mean kills ≥ max(random mean, spin mean) + 2.0. Seeds 500–504 are for checking the script only (no tuning
of the rule or the model).

## Results (final run, seeds 1000–1019, run once)

| Player | Mean kills | Per game |
|---|---|---|
| hybrid (model + rule) | **5.75** | 4 7 5 6 7 5 4 7 5 7 5 6 5 4 6 7 7 5 7 6 |
| spin (turn right + shoot) | 4.55 | 5 5 6 4 4 4 6 6 5 3 3 4 3 5 5 4 3 4 7 5 |
| random | 1.35 | 0 2 1 1 2 1 0 3 0 1 4 0 1 2 2 2 2 2 1 0 |

**Verdict: FAIL.** The rule needs hybrid ≥ 4.55 + 2.0 = 6.55; the hybrid got 5.75. It beats spin in 14 of 20 games
(2 ties) and random in all of them, but not by the margin we set. ViZDoom is **not runnable**; the rule is not changed
after the fact. Files: `docs/vizdoom-play-results/summary-*.json`.

**Why (looking at the run, for the next attempt):** the hybrid dies in every game: it only knows where the nearest
monster is, not that 26 bullets run out or that a monster behind it is hitting it. Ideas for a later, newly
declared test: a "monster close / hurt" input, or a learned student instead of the fixed rule.
