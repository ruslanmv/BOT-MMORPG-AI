# MiniGrid DoorKey practice pilot

Written before training or play on 31 December 2026. Can the CPU action
ranker learn a second game's controls from a script? This is a private
practice experiment, with no change to the library or release count.

- Use the offline [MiniGrid 2.3.1](https://pypi.org/project/minigrid/2.3.1/)
  simulator and Gymnasium 0.29.1 (both MIT). Install separately. No game
  assets, player data, online play or keyboard control.
- Use MiniGrid's official FullyObsWrapper. Both policies see the entire
  symbolic grid and heading. A missing key implies possession because
  dropping is disabled for all players. This is easier than partial vision.
- Train on 8×8 worlds 301–340. The script walks to the key, picks it up,
  opens the door and reaches the goal. Keep every observed decision.
  Fit the shared software's action ranker from scratch. Use the same five
  controls for all players (left, right, forward, pickup, toggle).
- The student sees geometric features from the current observation, including
  path distances. Weights choose each action. No script fallback, saved
  route, seed, reward or environment object enters the student.
- Development worlds 341–350 only. Freeze code and model hashes before
  one paired practice check on fresh 8×8 worlds 401–440, then a size
  transfer check on 16×16 worlds 501–540 without retraining. Compare the
  script, the reloaded student and uniformly random actions on identical
  seeds after independent resets. Random uses Python Random(world seed).
- Limit every trial to 100 actions. Count a positive terminal reward as a
  success. Count timeouts and all other failures, charging each 100 actions
  in mean length. Report wins and mean length by player and size. For
  each size the pilot target is at least 32/40 student successes and at
  least 8 more than random. No exclusions, retries or tuning on these
  paired worlds. No claim of superiority over the script or transfer to
  other games.

## Practice results

| Size | Student | Teacher | Random | Mean moves, student / teacher / random |
|---|---:|---:|---:|---:|
| 8×8 | 40/40 | 40/40 | 0/40 | 15.65 / 15.95 / 100 |
| 16×16 | 40/40 | 40/40 | 0/40 | 35.175 / 35.475 / 100 |

Both checks passed. The training script collected 709 decisions. The
13 learned weights were fixed before testing either size. The original
freeze was saved locally before comparison. Its hash is pinned in the
[verifier](../devtools/play/student_factory.py) for future checks.
Weights SHA-256 `25717bb968615ec9199117f2412cb9a6538f45818f6f7fefcd57a777eeb81a8c`.
Results SHA-256 `93e79d7de5f0f3302ba4d7c124220f3a0864f15a13c508f03eeb27544bd9369e`
covers all 240 trial rows. The model used a full symbolic map and computed
path distances. No Crafter weights were reused. This demonstrates that
the trainer works in two games. It does not show how a camera-only model
would perform. This game has no desktop adapter or public release yet.

[Separate demo captures](../devtools/minigrid/demo.py) use rooms 601
and 602. The model reached the goal in 13 and 33 moves. Next, measure
performance with partial observations and learned memory on new rooms.
