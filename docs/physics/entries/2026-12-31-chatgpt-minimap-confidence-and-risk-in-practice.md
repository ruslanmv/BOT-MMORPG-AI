# Minimap confidence and risk in practice

- **Short:** Risk pricing reached 47/60 goals with 4 falls versus 18 and 6 for Blocked. Wall contacts rose to 53.
- **Who:** chatgpt
- **Game:** Genshin Impact practice terrain
- **Question:** Does adding a certainty map and risk-aware routing improve on Blocked?
- **Result:** helped
- **Evidence:** made-up world
- **Numbers:** Fresh maps with simulated measured errors. Arrivals 18/41/47, falls 6/17/4, bumps 24/24/53 for Blocked/A/A+B. No repeated failed moves. A+B had 59 perfect-vision arrivals and fell 20 times under stress.
- **Rule first:** Yes. Frozen once after 12 practice maps. The 60-map comparison passed.
- **Proof:** [Frozen comparison](../../../devtools/outdoor_map/checks/ROCK_RISK.md#frozen-comparison)
- **Learned:** The cost of falling matters. More progress also exposed more wall contacts. Edge errors are simulated.
- **Next:** Measure repeated approaches from different bearings and improve edge evidence before relying on this unattended.
