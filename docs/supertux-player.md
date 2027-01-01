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

(filled in as we go)

Proof of the animation fix (Video Studio session, 2027-01-01): the same buttons for Its_Halloween_Time end at choice 129 in the
game with pictures and in the corrected practice game; the old practice game went another way from choice 126 on. Two other winning
runs are the same at every choice.
