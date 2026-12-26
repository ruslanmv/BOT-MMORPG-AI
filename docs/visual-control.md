# Visual control for MissionWorld and Luanti

## Development protocol

Base for this integration is `ultimate` at `42d9470`. These checks repeat a local
prototype studied at `fad03da`. The development worlds have already been seen.
Do not use these results as a fresh evaluation of a trained student.

| Check | Fixed rule |
|---|---|
| MissionWorld | IDs 2900–2959, farm 8 herbs, defeat 10 monsters or reach 3 flags in order. Keep the manager's 2 attempts, 150 steps per attempt, 400 actions and 600 seconds. Each task needs at least 36/60 and 18 more successes than seeded random, with zero action, step or attempt overruns. Report first tries and complete routes within one attempt separately. |
| Memory | Compare the visual planner with a variant that tries gathering after each move. Record completion on all 60 farming missions, total actions on paired successes, automatic recoveries and the final bag reading versus the referee. No independent counter is available for flags or kills. |
| Learning | On mixed teacher and student turns and forced recovery steps, check one student observation per input frame and advance cooldowns once with the move sent. Replay a recorded sequence to verify label, action and event alignment. Keep old recording keys readable. |
| Event recognition | Replay the saved detector on the published teacher splits (900–959 and 1900–1959). Require macro F1 within 0.005 of each reported value. Score transition t against picture t+1. |
| Luanti | Offline tests must pass for marker bearing, backing labels, alternating sidesteps, bounded search, time gaps and key release. No claim about 3D completion without game traces. Use only 23001–23040 for practice. Leave the [final worlds](open-world-m1-task.md) untouched. |

The expert and referee may access game state. Both visual players get only
the current picture, their objective, and memory of earlier observations and
commands. The MissionWorld planner deliberately uses the default renderer's
palette and geometry. It sets a reference for that renderer only.
