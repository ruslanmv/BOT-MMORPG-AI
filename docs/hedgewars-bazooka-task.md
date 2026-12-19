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

## Retry v2 with a terrain picture (owner asked, 2026-12-19) — written before any v2 test
- The student also gets a **terrain picture**: a 24 × 12 grid of solid/empty cells covering the
  box from 100 px left of the leftmost hedgehog to 100 px right of the rightmost, and from 600 px
  above the higher one to 50 px below the lower one (filled with the game's obstacle test).
- Shots to the left are mirrored (picture, dx, wind and angle) so the network learns one side.
- Training/tuning data: the 10 training maps plus the 6 v1 test maps (used up), seeds 1-5 / 1-3.
- **New final test, run once:** maps **Cake, Eyes, Hydrant, PirateFlag, Islands, Ruler**, seeds
  1-3, 6 scenarios each, winds −50, 0, 50; the student is frozen (hash here) first.
- Same baselines and the same pass rule: student ≥ random + 0.25 AND ≥ no-wind + 0.05.

### v2 tuning (v1 test maps, already used up; final maps not touched) — 2026-12-19
Share of hittable scenarios hit, on the 6 v1 test maps (no-wind baseline 0.447, random 0.022):

| Student version | Trained on | Score |
|---|---|---|
| full 24 × 12 picture | 10 training maps | 0.132 |
| pooled 12 × 6 picture | 10 training maps | 0.157 |
| height profile only | 10 training maps | 0.305 |
| blank picture (picture removed) | 10 training maps | 0.350 |
| pooled 12 × 6 picture | 10 + 21 extra maps (535 more scenarios, 1,927 training rows) | 0.239 |

No version came close to the no-wind aim (0.447), so **v2 stops here** and the final test was
**not run**: the 6 final maps (Cake, Eyes, Hydrant, PirateFlag, Islands, Ruler) stay unused for a
better design. What we learned: the terrain picture makes the student worse, not better (the less
picture, the higher the score), and more maps did not fix it. The no-wind aim is simple physics
and already strong; a better next design is a student that only **corrects** the no-wind aim for
wind and obstacles, instead of choosing a shot from scratch. Extra-map data:
`.dev-data/sims/runs/hw-train2.jsonl` (ClimbHome had no usable spots; Control timed out).
