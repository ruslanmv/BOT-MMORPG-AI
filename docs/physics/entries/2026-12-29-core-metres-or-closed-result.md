# Metres or closed: the result

- **Short:** Eyes that say metres do not learn from fewer pictures (Luanti, 48 exam worlds)
- **Who:** core
- **Game:** Luanti
- **Question:** Do eyes that learn metres need fewer pictures?
- **Result:** did not help
- **Evidence:** practice
- **Numbers:** AUC with 4, 8, 16, 32 worlds: metres 0.847, 0.879, 0.889, 0.890; closed 0.850, 0.882, 0.895, 0.898
- **Rule first:** yes: with 8 worlds at least 0.01 better AUC, above zero in 95 % of the draws
- **Proof:** branch `feature/walk-with-map`: `docs/math-autonomous-play.md`, `devtools/outdoor_obstacles/physics_eyes.py`
- **Learned:** Ask the eyes only "closed?". Physics belongs where distance and speed are known: map, planning, checker. One network and two seeds.
- **Next:** eyes that also learn the height of the ground (running)
