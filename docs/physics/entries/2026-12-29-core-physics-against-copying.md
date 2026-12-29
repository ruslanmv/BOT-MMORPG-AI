# Physics, map and checker against copying keys

- **Short:** Physics, map and checker: 43 instead of 19 of 120 arrive (made-up world)
- **Who:** core
- **Game:** made-up worlds
- **Question:** From the same pictures: does a player with built-in physics arrive more often?
- **Result:** helped
- **Evidence:** made-up world
- **Numbers:** 43 against 19 of 120 with 1,000 pictures; physics without map and checker: 28
- **Rule first:** yes: at least 20 more of 100 runs; it got exactly 20.0
- **Proof:** branch `feature/walk-with-map`: `docs/open-world-results/physics-small.jsonl`, `devtools/open_world/physics_test.py`
- **Learned:** Passed just at the limit. It still falls in 63 % of the runs; with perfect eyes it arrives in 20 of 20. Not shown: which part gives most, and anything about a real game.
- **Next:** metres or open/closed in Luanti
