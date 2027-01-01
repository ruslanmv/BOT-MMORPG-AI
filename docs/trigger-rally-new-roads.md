# Trigger Rally: can the AI drive roads it has never seen?

The [first driver](trigger-rally-student.md) passed 10 of 10 on one known, easy road. This test asks the
harder question. Everything runs in the game's own physics, without a window, in our sandbox.

## The rule (written before the final)

- **Roads:** every original road the program can load. Left out: several laps, no road map, no surface map
  or another picture format. The list and the reasons are in `roads.py`.
- **Split by folder name only** (SHA-256), before any driving: one third **final**, a quarter of the rest
  **check**, the others **practice**. The old road (Warm Up) counts as spent. Roads that share a map folder
  always stay together.
- **A pass** = every checkpoint in order, no reset, inside the game's own time limit, with the game's
  penalty of 2.5 s for each second off the road.
- **The final runs once**, one lap on each final road, after the driver and all code are frozen by hash.
- **The AI passes the test** if it beats the old driver and the same-size untrained network by at least
  half of the roads, and is not worse than the rule-based teacher by more than two roads.
