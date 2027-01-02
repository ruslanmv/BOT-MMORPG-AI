# SuperTux: can an AI learn to play levels it has never seen?

Season 2 of our SuperTux work. The [first model](https://huggingface.co/ruslanmv/autoteach-supertux-world)
only recognises the world in a picture. This one plays.

## The rule (written on 2027-01-01, before any final level was played)

- **Game:** the original SuperTux 0.6.3, its own physics and levels, built without a window (`devtools/supertux_player`).
- **What the AI sees:** the blocks, coins and enemies around Tux (24 × 18 squares), and Tux's own speed.
  It does not see the whole level, and it does not know how far the finish is.
- **Levels:** every original level with a finish line and one room, split by a fingerprint of its name:
  84 to practise, 39 to check, 22 final. The 5 Halloween levels are kept back too.
- **A try** starts at the beginning of the level, as small Tux. It ends at the finish, when Tux is lost, or
  after 10 seconds without getting closer to the finish. No checkpoints, no help.
- **Score:** each level gets 3 tries with different luck (Tux has lives in the real game). A level is won if
  one of the tries reaches the finish. The one-try result is reported as well.
- **The AI passes** if, on the 22 final levels, it wins at least 5 levels more than each simple player (random
  buttons, only run right, simple jump rule, untrained network) with the same 3 tries.
- **Halloween** is reported separately and does not decide the pass: it is the story of the video.
- Each built-in law can be switched off alone (`TUX_WITHOUT=touch,walls,holes,inertia`), to measure what it brings.
- **The final runs once**, after the model and the code are frozen by hash.

## What we learned

## Where it stands (2027-01-02): it plays, but it does not pass, so the final was not run

Practice, 84 original levels it never learned from, one try each:

| Version | Levels finished | Way through the level (average) | Lost / stuck |
|---|---|---|---|
| First dream player (d9) | 6 | 30.1% | 59 / 19 |
| The same without the built-in touch law | 3 | 24.8% | |
| Round 1: more lessons, inertia law, enemies corrected | 5 | 31.7% | 62 / 17 |
| Round 2: learns from what its own plans really lead to | 7 | 27.5% | 62 / 15 |

- No version can be told apart from the first one (way: round 1 +1.6 points, 95% range -4.5 to +8.0; round 2 -2.5, range -8.4 to +3.1).
- The levels it finishes change from version to version: only `thompson-level1` was finished by all three.
- The forecast of enemies got much better (0.66 to 0.24 to 0.17 pixels), the play did not. **A better forecast on average is not a better
  player.** What counts is the forecast in the few moments that decide.
- The same planner with a real copy of the game instead of the learned one gets 64% of the way on 12 check levels (learned: 20%). So
  planning works, and the learned imagination is the weak part.
- We had allowed two rounds of improvement, both are used. The 22 final levels and the Halloween levels were never played; they stay closed
  for a better idea.
- **Ideas not tried:** learn to know when the forecast is unsure and then wait; think again at every step instead of every few; a small
  player network that learns from the planner with the real copy of the game.

Proof of the animation fix (Video Studio session, 2027-01-01): the same buttons for Its_Halloween_Time end at choice 129 in the
game with pictures and in the corrected practice game; the old practice game went another way from choice 126 on. Two other winning
runs are the same at every choice.
