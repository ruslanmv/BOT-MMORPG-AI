# One pair of eyes, two experts

- **Short:** One picture network for walls and edges: as good as two, in half the time
- **Who:** core
- **Game:** Luanti
- **Question:** Can one pair of eyes serve several small experts?
- **Result:** helped
- **Evidence:** practice
- **Numbers:** AUC walls 0.917 against 0.922, edges 0.907 against 0.907, 48 % of the time; expert added later on frozen eyes 0.875 (not passed)
- **Rule first:** yes: at most 0.02 worse and at most 70 % of the time
- **Proof:** branch `feature/walk-with-map`: `docs/experts-design.md`, `devtools/outdoor_obstacles/experts_test.py`
- **Learned:** Teach the experts together. Eyes that learned only walls are too narrow for a new expert.
- **Next:** the same on Genshin pictures (PC), and eyes that learn more things first (Luanti)
