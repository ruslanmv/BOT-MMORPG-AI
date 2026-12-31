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
