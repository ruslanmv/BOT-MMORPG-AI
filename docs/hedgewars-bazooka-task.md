# Hedgewars — bazooka shot model (written before any training, 2026-12-19)

Hedgewars 1.0.2 (GPL-2.0, apt), offline, headless (`hwengine --lua-test`, virtual screen).
Harness: `devtools/sim_games/hedgewars/hw_shots.py` + `shots.lua.tmpl`.

## Setup
A run loads one hand-drawn map with a seed and places 6 shooter/target pairs on the ground, chosen
with the game's own random numbers and obstacle test (250-900 px apart, nothing just above the
shooter), all fixed before any shot. Land is solid and both hedgehogs are put back after every
shot, so shots never change the world. A shell is launched with an angle and a power through
the game's physics (gravity and wind). **Hit** = the shell explodes within 40 px of the target
(bazooka blast radius ~50 px).

## Teacher and student
- **Teacher:** for each (scenario, wind) the game tries a grid of 18 angles × 9 powers (162
  shots); the shot that lands closest is the label. Only scenarios where the grid has a hit count.
- **Student:** a small neural network that sees only the target offset (dx, dy) and the wind,
  and picks one of the 162 grid shots. It never sees the map.

## Splits
- **Training maps (10):** Bamboo, Castle, Hammock, Hogville, Mushrooms, Sheep, Trash, Tree,
  SB_Grassy, SB_Oaks; seeds 1-5; winds -60, -20, 20, 60.
- **Final test, run once:** **new maps** Battlefield, Blizzard, Cheese, EarthRise, Hedgewars,
  Lonely_Island; seeds 1-3; **new winds** -50, 0, 50.

## Baselines on the test (same scenarios)
- `random`: a random grid shot.
- `no-wind`: the best grid shot found on that very scenario with wind 0, fired in the real wind
  (knows the map, ignores the wind).
- `teacher`: the best grid shot at the real wind (the ceiling; defines "hittable").

## Pass rule (pre-declared)
Over the hittable test scenarios: student hit rate **≥ random + 0.25** AND **≥ no-wind + 0.05**.

## Before the final test (2026-12-19)
Training data: 10 maps × 5 seeds × 6 scenarios × 4 winds × 162 shots; 740 (scenario, wind)
pairs had at least one hit. Student trained once (400 epochs, no tuning on any test data).
Frozen model sha256 prefix **`c5484f4ba42ceac6`** (`.dev-data/sims/runs/hw-student.pt`, made by
`hw_student.py train`). No test-map shot existed when this was written.

## Result (2026-12-19): FAIL
Final test, run once: 6 new maps × 3 seeds × 6 scenarios × new winds (−50, 0, 50); 197 of the
(scenario, wind) cases were hittable by the teacher's grid. Model hash checked: `c5484f4b…`.

| Shot chooser | Hit rate |
|---|---|
| teacher (best grid shot at the real wind; ceiling) | 1.000 |
| no-wind (best grid shot on that spot without wind) | **0.447** |
| **student** | **0.386** |
| random grid shot | 0.022 |

Rule: ≥ random + 0.25 ✅ (0.386 ≥ 0.272), ≥ no-wind + 0.05 ❌ (0.386 < 0.497). **FAIL.**
The student never sees the map, while the no-wind baseline searches the real terrain of each
spot; on hand-drawn maps the terrain (walls in the way, hill shapes) decides more than the wind.
Next try (new rule first): give the student a small picture of the terrain between shooter and
target, or let it pick among a few candidate shots that a quick terrain check confirms. Data:
`docs/hedgewars-results/hw-test.jsonl`.
