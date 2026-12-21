# Miniworld: walk to the red box (tier B runnable, hybrid; pre-declared 2026-12-21)

**Game:** [Miniworld](https://github.com/Farama-Foundation/Miniworld) `MiniWorld-OneRoom-v0` (Farama, Apache-2.0): a
room with a red box; success = the agent reaches the box (the environment's own signal) within 180 steps.
Actions: turn left / turn right / move forward. 🟢 eligible; simple 3D look → 🧪 test world.
Tool: `devtools/sim_games/mw_play.py`.

**Player (hybrid):** the published watch model `ruslanmv/autoteach-miniworld-box` (red box left / ahead / right / not
visible, from the 160x120 first-person picture only; fresh macro-F1 0.998) plus a fixed rule written before any run:
left → turn left, right → turn right, ahead → forward, not visible → turn left. No new training.
**Baselines:** random action; always forward.

## Validation (seeds 500-509, before the final)

| Player | Success | Mean steps |
|---|---|---|
| hybrid | 10 / 10 | 33.2 |
| random | 1 / 10 | 169.6 |
| forward | 1 / 10 | 163.6 |

## Pass rule (pre-declared, written after validation and before the final)
On the 20 final episodes (seeds 1000-1019, run once): hybrid success rate ≥ max(random, forward) + 0.40 **and** ≥ 0.70.

## Final test (seeds 1000-1019, run once): **PASS**

| Player | Success | Mean steps |
|---|---|---|
| **hybrid** | **20 / 20** | **34.1** |
| random | 4 / 20 | 164.1 |
| forward | 1 / 20 | 171.4 |

1.00 ≥ max(0.20, 0.05) + 0.40 and ≥ 0.70 → **PASS**. Published `ruslanmv/autoteach-miniworld-play` (🎮 runnable, 🧪 dev),
play-events.v1 for all 20 rooms, evidence video (10 rooms, 55 s, 720x540 at 10 fps = one frame per move). Replays are
deterministic (seed 1003: 21 steps, same as the final). The app's ▶ Play has no Miniworld player yet ("this app
version cannot play this game yet"); the package already lists it.
