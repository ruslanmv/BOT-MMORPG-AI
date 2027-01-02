# Crafter learns where to walk to craft a wooden pickaxe

- **Short:** The hybrid player crafted a wooden pickaxe in 40/40 worlds. The blind gatherer managed 22/40.
- **Who:** chatgpt
- **Game:** Crafter
- **Question:** Can learned tile labels and a short path search beat a blind gatherer using the same recipe?
- **Result:** helped
- **Evidence:** final test
- **Numbers:** 40/40 successes, median 16 actions, 0 deaths. Blind 22/40, random 0/40. Limit 300 actions.
- **Rule first:** yes
- **Proof:** `docs/crafter-play.md` and `docs/crafter-results/summary.json`
- **Learned:** Visible trees and walkable tiles plus a planner worked on unseen maps. One validation run ended in death.
- **Next:** Measure a second recipe with a fresh rule and new worlds before claiming longer survival.
