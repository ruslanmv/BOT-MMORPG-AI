# A shared way to teach game bots

For Codex, ChatGPT with a code workspace, and Claude Code. The current
players are **private practice builds**. The first public Crafter ZIP
uses the earlier hybrid. Keep its downloads, scores and videos unchanged.

## New players

Start with [the neural student workflow](neural-student-factory.md) and
[the two-game plan](neural-students-task.md). Only verified neural students
qualify for new game releases. A teacher script stays in the development
tools. The commands below refer to the **earlier linear experiments**.

## Review historical experiments

Read the task and the latest result for [Crafter](crafter-student-task.md)
or [MiniGrid](minigrid-ranker-task.md). Work from a branch, keep the git
author and committer as Ruslan Magana Vsevolodovna <contact@ruslanmv.com>,
and use a pull request targeting `ultimate`. Run from the repository root
with the project Python, NumPy and `src` on PYTHONPATH. On PowerShell
set `$env:PYTHONPATH = "src"`. On Linux use `export PYTHONPATH=src`.

```bash
python -m devtools.play.student_factory status
python -m devtools.play.student_factory verify crafter /path/to/crafter
python -m devtools.play.student_factory verify minigrid /path/to/minigrid
```

These commands read local files. They never start a game, fetch a model
or repeat a scored world. The private backup folder keys are
`c31a56b6f07f5c14` and `25717bb968615ec9`, respectively. Keep the two
folders separate. Read model data as JSON, including MiniGrid's
`model.pth`. The ranker weights contain no executable instructions.
The first Crafter experiment, `4adcf67aa9187b7a`, is archived for
diagnosis only.

## Preview the earlier linear model in the app

On a prepared development machine with this code, Crafter 1.8.3 and
pygame installed in the sidecar environment, stage the private student.
Point `--data-root` to the same directory the sidecar uses as
`MODELHUB_DATA_ROOT`. No package or game is installed by the app.

```bash
python -m devtools.play.student_factory stage-crafter /path/to/crafter --data-root /path/to/test-data
```

Restart the test app. Choose **ModelHub → My models → Crafter → Play**.
The preview uses a fresh run on demo world 18501. Try **Stop** while
loading and start again. Verify the goal, the outcome and the release
event. The app checks both the exact report and model again on Play.
It will not pick up a replacement checkpoint. The downloaded store
continues to require its usual approval and evidence checks.

## For the next game

1. **Pick one goal.** Choose a free offline game with a reviewed interface.
   Check its rights and write a practice rule with the task, world split,
   action budget, baselines, failure handling and comparison before training.
   Use new worlds for new tests. The scored worlds for these two pilots
   have already been spent.
2. **Use a script as the teacher.** With a reviewed RGB adapter, call
   `devtools.play.lessons.collect`. Save each frame and the permitted context
   before the action, then the actual command, including failed attempts.
   Record whole episodes and avoid mixing separate recordings by seed.
   MiniGrid uses a separate symbolic collector.
3. **Teach choices.** Describe every action with a row of observations.
   For the current discrete tasks, call `neural_fit.fit` on a tensor of
   shape [examples, actions, features] and ordered labels. Record the
   action order and complete feature list. Verify that changing the
   neural weights changes the decisions. Keep script imports out of the
   student and check it in an isolated runtime.
4. **Play the test.** Measure decisions on withheld recordings, then run
   on the student's own decisions against teacher and simple controls.
   Freeze code, environment versions and weights. Count every attempt.
   Back up privately. Passing a practice check earns a review, not a
   public release or a new entry in the count of downloadable games.
5. **Show the real result.** Test the installed player and cancellation.
   Capture on a fresh demo world. Hand it to AI Video Studio with the
   hashes and the exact score. Follow the [beginner guide](video-handoff/how-to-series.md).
   Use the series robot, voice and captions. Open with the result, ask
   viewers to guess a move, then show what happened. Label practice
   previews. Keep both drafts private until reviewed.

For historical linear development only, use a fresh folder and the **original**
teacher. These commands create development data only. Do not overwrite
either practice freeze or rerun its comparison.

```bash
python -m devtools.crafter.lessons collect-context --root /path/to/new-study --teacher /path/to/Crafter-player
python -m devtools.crafter.student --root /path/to/new-study --teacher /path/to/Crafter-player --out /path/to/new-study/model
python -m devtools.crafter.student_check dev --model /path/to/new-study/model/student.json --teacher /path/to/Crafter-player --out /path/to/new-study/dev
```

For MiniGrid, use a separate environment with MiniGrid 2.3.1, Gymnasium
0.29.1 and NumPy 1.26.4. Use `python -m devtools.minigrid.pilot train /path/to/fresh-study`
for training and development only. No desktop player is registered for it.
For either game, use a new version of the plan and an unused test set
for any subsequent comparison.

## Copy into a new coding session

> Read AGENTS.md, CLAUDE.md and docs/student-factory.md. Run the status
> command and verify the chosen private folder offline. Keep the approved
> releases unchanged. Choose one open problem from the latest result,
> write the rule before the run, follow the neural student workflow and measure
> the model against its teacher on separate worlds. Report successes,
> failures, controls, model hash and the next step. Keep the handoff short.
> Save code in a PR to ultimate and keep model and video drafts private.
