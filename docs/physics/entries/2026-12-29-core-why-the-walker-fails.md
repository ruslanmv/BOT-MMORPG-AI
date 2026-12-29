# Why does the walker fail?

- **Short:** Our walker arrives in 35 % of the runs; falls are the biggest problem
- **Who:** core
- **Game:** Luanti
- **Question:** Which causes stop her on the way to the marker?
- **Result:** found
- **Evidence:** practice
- **Numbers:** 60 runs: 35 % arrive, 43 % have a fall; for 80 % about 4 of 5 of the failures must go
- **Rule first:** no, counted afterwards
- **Proof:** branch `feature/walk-with-map`: `docs/math-autonomous-play.md`, `devtools/open_world/solvable.py`
- **Learned:** Every one of the 20 places has a safe way within 46 of 120 seconds. The world is possible, the player is not good enough. Falls and walls both have to go.
- **Next:** eyes for edges and walls
