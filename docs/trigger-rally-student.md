# Trigger Rally · Can a tiny network drive Warm Up?

## Development contract written before training

Use only the original Cordo Kitcar and the [pinned Warm Up physics
probe](../devtools/trigger_rally/README.md). Every run starts a fresh process
from the same spawn. This measures recovery from steering and throttle errors
on a known course. There are **no new courses** in this test. Reserve entire
terrain families for a future final. No mountain stage, camera driving, live
input, official game score or public model claim.

At 10 Hz the student sees three numbers. A shared road planner finds the
heading error to a point at least 15 m ahead or the last point. Vehicle
physics supplies yaw rate and speed, centered at 14 m/s and divided by three.
Use a 3 → 24 ReLU → 3 neural network to choose steering, throttle and braking.
Clip each control to its legal range. No teacher corrections during scoring.

- Teach on an undisturbed drive and eight perturbed drives, seeds 101–108.
  Record correct actions **before** disturbances, plus executed actions and
  outcomes. Require every teacher drive to finish in time without a reset.
- Every 60 steps starting at step 30, add one seeded steering error uniform
  in ±0.18 for six steps and hold full throttle without braking. During each
  perturbation all drivers get the same override and steering offset for
  that step. Keep the 150 s stop and the original 10 Hz scoring.
- Freeze source, executable, data and weights before using seeds 801–810.
  Use the same ten perturbation schedules once each for the student, teacher,
  straight (teacher speed control only), heuristic (0.64 × heading error with
  teacher speed control and no yaw damping) and a randomly initialized
  network of the same size, with a different initialization per seed.
  Save the complete first student and teacher trajectories for visual review.
- A pass per drive needs four ordered checkpoints after spawn, no reset and
  at most 85 adjusted seconds. Add 2.5 × sampled off-road seconds. Stop on
  reset including automatic rollover recovery. Count timeouts and all resets
  as failures. Report checkpoint counts, raw and adjusted times, off-road
  time, resets and pass counts. Compare time across finishes only.
- **Development gate** requires at least 9 of 10 student passes, no student
  resets, at least eight more passes than both straight and random, at
  least as many passes as the heuristic, and 10 of 10 teacher passes.
  A tie shows no advantage over the cheap rule. Failing any condition
  blocks advancement. Never count these runs as a final or a release.
## Reproduction

The initial nine teacher episodes all passed. Their 6,641 clean labels
were mirrored left/right for training. Fit all weights with Adam for
60 epochs, batch size 128, seed 42. The hidden layer has 24 units.
The 171 learned parameters alone determine all three controls before
the scheduled disturbances. No scripted driving fallback is used.

Frozen before development scoring, SHA-256

- Neural weights `61a94ecff7b8cd42b36c31ce0772a597ddce5bd168781357777e6416814259c9`
- Protocol and sources `05277d2faa9628fefec741ddf0852acbafe1a3143f68d809b174fde7feff52f4`
- Native driver `63678bc74e04693d1a530d4f4490b1ba766299ca51f7b574579b21f187d9b264`
- Lessons `929c4a6ce2f39fdefaf22a11675cbc4721af03749d803b1d29305a530a3953b5`

Prepare [PSim and Warm Up](../devtools/trigger_rally/README.md) once. Run
from the repository root with the project installed or with `src` on
`PYTHONPATH`. This check used Python 3.12.14, NumPy 1.26.4 and a single
BLAS thread on Linux x86-64. Different builds can yield different hashes.

```bash
export BOTMMO_DEV=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
python -m devtools.trigger_rally.student teach
python -m devtools.trigger_rally.student train
python -m devtools.trigger_rally.student benchmark
python -m devtools.trigger_rally.student trace
```

All files stay private under `.dev-data/trigger-rally-student/`. Each
`lessons.npz` row holds the three observations, clean controls, executed
controls, seed and step. `lessons.json` holds the corresponding drive
outcomes. `freeze.json` records hashes including the rule above this section,
source files and local driver. `benchmark` creates a start marker before
scoring. On a completed run it reads the existing report. If interrupted,
preserve the directory and report the interruption.

`trace` verifies the saved trajectories without another drive. The JSON
stores the route, ordered goals and seed 801. Both the student and teacher
have ten samples per simulated second. Each frame contains x, y, z, forward
x and y, velocity x and y, yaw rate, on-road flag, reset timer, executed
turn, throttle, brake and the number of post-start checkpoints reached.
The last frame has no next action, recorded as zeros. Label any animation
as a telemetry replay. It contains no rendered game footage.

## Development result

The network cleared all four checkpoints within the limit on all ten new
disturbance schedules. The teacher and the simple steering rule did too.
The neural driver averaged 1.24 seconds quicker than the rule on adjusted
time and 0.225 seconds slower than the teacher. This supports the practice
gate, with no advantage in completion rate over either competent baseline.

| Driver | Passes | Mean checkpoints | Mean raw finish (s) | Mean adjusted finish (s) | Mean off road (s) | Resets |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Neural student | 10/10 | 4 | 73.92 | 74.045 | 0.05 | 0 |
| Teacher | 10/10 | 4 | 73.82 | 73.820 | 0 | 0 |
| Steering heuristic | 10/10 | 4 | 74.66 | 75.285 | 0.25 | 0 |
| Straight | 0/10 | 0.1 | — | — | 120.86 | 2 |
| Random weights | 0/10 | 0.1 | — | — | 22.03 | 0 |

All 50 drives are included. Off-road time and checkpoint means include
failures. An idle car on the road can time out with zero off-road time.
The student briefly went off-road on seeds 802, 803 and 808, up to 0.3 s.
The probe sees reset state at 10 Hz. It cannot count rolls independently
or guarantee that a short off-road excursion was observed. Generalization
to an unseen road and operation in the rendered game remain untested.

- Report SHA-256 `82e30d759b225c2277fb52934c7546b78e3020ebe40a4251c1537d723f5b6db8`
- Trajectories SHA-256 `f6a57bcf2a5a9c0fd1a48b1c9029d8ef859f75ba802158696bcb57cf5d32f6b5`
