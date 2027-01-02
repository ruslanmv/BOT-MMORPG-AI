# World-model kit: an AI that thinks ahead in its own head

For the next session (Claude Code, ChatGPT or a person) that makes a playing AI. Built for SuperTux
(`devtools/supertux_player/`), meant to be reused. Read this first, it saves a day.

## The steps

| Step | Command (after `export PYTHONPATH=. OMP_NUM_THREADS=1 BOTMMO_DEV=1`) |
|---|---|
| Build the game without a window | `python -m devtools.supertux_player.build` |
| Collect moments | `python -m devtools.supertux_player.dream watch OUT.npz MINUTES PLAYER.pt [DREAM.pt]` |
| Learn what happens next | `python -m devtools.supertux_player.dream learn A.npz,B.npz DREAM.pt STEPS` (36000 is a full training, about 12 minutes) |
| Play | `python -m devtools.supertux_player.dream test DREAM.pt practice > result.txt` |
| Find out why it loses | `python -m devtools.supertux_player.checks missed / foes / deaths` |
| Is the new one better? | `python -m devtools.supertux_player.checks compare NEW.txt OLD.txt` |

## What to reuse for another game

1. **A world to practise in** (`world.py`, `agent.cpp`): one step, a look around, and save / go back.
2. **Two small networks:** what happens to me, and what the others do.
3. **Planning:** about 100 futures each move, the best one wins, its first move is played.
4. **Physics that is given, not learned:** do two boxes touch, walls, holes. Switch off with `TUX_WITHOUT=touch`.
5. **A map of its own** from what it has seen. Never the real future, never where the finish is.

## What we learned

- **Look at the deaths before you train longer.** More practice gave +3 points of the way. Looking showed that a third
  of the deaths by enemies were called safe, and giving the touch as physics fixed most of that in 78 seconds.
- **Practise every move near danger** in a copy of the game: about ten times more moments of being lost.
- **Let it practise with its own mistakes.** Data from other players does not show the places where it gets lost.
- **Copying and practice by reward alone** finished about 1 of the 39 check levels. Planning in a
  learned model finished 6 of 84 practice levels so far; the two numbers are from different levels.
- **Every kind of enemy needs its own number.** Two kinds that shared one could not be told apart.
- **Is the game without a window the real game?** SuperTux moves its animations only while drawing, so enemies that wait
  for one stood still. Compare a run with and without the picture before you record anything.
- **A fair comparison:** same data, same number of training steps, nothing else running on the computer, all levels, saved in a file.

## When to stop

Two rounds without a clear step forward: write down what was learned, and go on with the next game.
