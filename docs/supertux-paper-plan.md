# SuperTux paper: what we test, decided before the results

Topic: **does built-in physics help a learned world model to play levels it has never seen?**
The pass rule, the levels and the one final stay as written in [supertux-player.md](supertux-player.md).
Written on 2027-01-01, before any of the runs below.

## The question

The player learns a small model of the game (the "dream") and plans in it. Three laws can be built in:

| Law | What is given | What is still learned |
|---|---|---|
| touch | when, where and from which side two moving boxes meet | what a touch does (lost, or the enemy is beaten) |
| walls | nobody goes through a solid block | everything about speed, jumps and slopes |
| holes | nothing counts while there is no ground below | how far a jump carries |

- **H1:** with the touch law the model sees more deaths by enemies coming.
- **H2:** the player gets further and finishes more levels with the laws than without.
- **H3:** with the laws less practice data is needed for the same quality.

## The comparison

- **Versions:** all laws; without touch; without walls; without holes; without all three.
  Same network size, same data, same training time, same planner.
- **Repeats:** 5 training runs (seeds) for each version, 3 tries for each level.
- **Levels:** the 39 check levels. The 22 final levels are played once, by the frozen main version and the simple players only.
- **Main number:** levels finished (a level counts if one of 3 tries reaches the finish).
  Second: how far on average. Third: deaths seen coming and false alarms, on levels that were not in the training data.
- **How sure we are:** differences level by level, with a 95 % interval from resampling levels and training runs.
- **Less data:** 10 %, 30 % and 100 % of the same practice data, for all laws and for none.
- **Other methods:** simple players, copying, practice by reward (PPO), and the teacher that looks ahead in the real
  game (an upper mark: it uses a copy of the game, which the AI may not).

## What we will say openly

- The check levels were used while we built the player, so the comparison is about building; only the final is unseen.
- The AI gets blocks and enemies as numbers from the game, not the picture.
- Planning in a learned model and physics inside networks are known ideas. What is new has to be checked against the
  literature before we claim anything.
- Early numbers were measured on later moments of the same levels, so they are hints, not results. The table for the
  paper needs moments from levels that were kept out.
- Every result is reported, also when a law does not help or the final fails.

## Early hint (not a result for the paper)

Same data, same 78 seconds of training, one run each: deaths by enemies seen coming 51 % without and 81 % with the
touch law; false alarms 318 and 140.
