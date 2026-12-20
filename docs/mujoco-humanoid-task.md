# MuJoCo Humanoid: standing, falling or down? (model factory, 2026-12-20)

**Game:** [MuJoCo](https://mujoco.org) Humanoid through [Gymnasium](https://gymnasium.farama.org/environments/mujoco/humanoid/)
(`Humanoid-v5`), free and open source (Apache-2.0 / MIT). 🟢 distribution eligible. Runs here on CPU with
`MUJOCO_GL=egl` (640x360, about 12 steps/s); `osmesa` fails in this sandbox.

**Recorder:** `devtools/sim_games/mujoco_run.py` (venv `.dev-data/sims/venv-mujoco`, Python 3.11,
`gymnasium[mujoco]` + pillow). Random actions with a per-episode strength (0.1-1.0), so the body stays up
for different times. Label from the simulator: torso height `qpos[2]`, `standing` ≥ 1.1, `falling` 0.5-1.1,
`down` < 0.5. Every 2nd step, 150 steps per episode.

| Split | Episodes (seeds) | Pictures | standing / falling / down |
|---|---|---|---|
| Train | 40 (1-40) | 3,000 | 486 / 467 / 2,047 |
| Fresh test | 15 (10001-10015, never seen) | 1,125 | 162 / 176 / 787 |

## Result

Trained with `train_from_sim.py mujoco` (192x108, balanced effort): AutoTeach gate **accepted**.

Fresh test (`eval_model.py mujoco`): **1,022 / 1,125 right (91%)**, macro-F1 **0.884**; always-"down" guessing
70% / macro-F1 0.274, so the bar was 0.374. Per class F1: standing 0.97, down 0.94, falling 0.74.
Main mistake: "down" read as "falling" (74 pictures), a body almost on the floor. 2.8 ms per picture on CPU.

✅ Published `ruslanmv/autoteach-mujoco-pose` (🧪 Test world, Apache-2.0), approved (audience dev), evidence video
`bot-mmorpg-ai-videos/autoteach-mujoco-pose.mp4` (45 s on the fresh falls, 297/360 frames right), Game Library card.

**Next idea:** a closed-loop "stay up" controller is a different problem (needs RL); this model is perception only
and must not be advertised as gameplay.
