# Planning ahead with saved moments

- **Short:** Trying moves ahead in a saved football game: 70:0 goals instead of 18:3
- **Who:** studio
- **Game:** Google Research Football
- **Question:** Does trying options ahead in a copy of the game make our player stronger?
- **Result:** helped
- **Evidence:** practice
- **Numbers:** 70:0 goals against 18:3 in the same 8 matches (better in 8 of 8, p = 0.004)
- **Rule first:** yes
- **Proof:** branch `autonomy-math`: `docs/autonomy-math-results/plan.jsonl`
- **Learned:** Works only where a game may be saved and restored, so it is a teacher for open games, not a player for commercial ones. Eight matches, one level.
- **Next:** a network learns from this planner
