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

## Results
(filled in after the final run)
