# Blobby Volley 2 • can a neural player win a match?

## Rules written before training

Use the CPU and the local Debian 1.1.1+ds engine. Use its DuelMatch, original
collision handling, default rules and stock Lua opponents. One normal movement
and jump choice per 75 Hz game tick. No rewinds, controlled ball, state edits,
online play or mid-game coaching at evaluation. Scores come from the game.

We train with reduced, hyp014 and axji-0-2. Use Union for development checks.
Only practice opponents can appear in the app and replay. No training examples
from development or the final matches. A script teaches, a data-only neural
network chooses actions. A shared physical prediction of the ball is allowed.
No opponent identity, future input, script decisions or access to the other
player's private state in the learned policy.

## Short match comparison

First to three with a two-point lead. End at 13,500 ticks (180 simulated
seconds) if nobody wins. Every timeout counts as a non-win. Record each score,
side, serve, seed, length and timeout. Use the same game settings and opponent
seeds for the student, the teacher, a simple player that follows the ball and
jumps nearby, and the same network with its original random weights.

- Teaching uses seeds 100–999. Practice replays and Play use 17–99.
- Development uses Union with seeds 1201 and 1202 on both sides, with each
  first server, at native script delays 24 and 17. Require at least 8 of 16
  student wins before freezing. Use only these or practice games for tuning.
- The one-time test uses **com_11** and **gintonicV9**, never used in practice.
  Cross both opponents with delays 24, 17 and 8, seeds 4001 and 4002,
  both player sides and both first servers. This makes 48 starts per player.
  Higher delay means an easier opponent. The game also applies shot errors.
  Mirrored starts and repeated serves may be correlated.

**Pass** requires at least 24 of 48 wins, at least one win against each
opponent, and at least 12 more wins than the untrained model. Show the
comparison with the simple player and teacher even if they win more.
Do not claim to beat the strongest setting. Freeze code and weight hashes
in Git first. Never tune or run a second final on these games.

Separately play a first-to-15 exhibition against reduced at delay 18, seed 51,
on the left serving first. Use the same two-point lead and a 15-minute limit.
Report the outcome independently. Verify a completed practice match in the app
and cancellation on another start. No public release or game count change.
