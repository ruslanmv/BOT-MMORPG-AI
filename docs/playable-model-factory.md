# From a game script to a downloadable player

Try the [Crafter player](https://huggingface.co/ruslanmv/autoteach-crafter-play)
or [watch the tutorial](https://huggingface.co/datasets/ruslanmv/bot-mmorpg-ai-videos/resolve/ce83b858620f2f7ff06e7e702179d092d8522079/tutorials/autoteach-crafter-play/tutorial-16x9.mp4).
Download `player.zip`, extract it, install the pinned dependencies in a fresh
Python 3.12 environment and run `python play.py`. The simulator is installed
separately. The ZIP includes the model, local controller and trial evidence.
The desktop app has its own release and approval process.

## New releases

Use the [neural student workflow](neural-student-factory.md). Store the
trained action network on Hugging Face. Keep the complete teacher in
the development tools. The hybrid examples below document older players.

## What counts toward 100

Track unique playable tasks by game, goal, controller, frozen weights and release
revision. A new packaging revision, tutorial, duplicate model or second camera
angle adds no new skill. The dashboard's runnable count includes bots written
entirely in code. Keep those, watch-only classifiers and unfinished candidates
separate from the count of tested ML players.

| Component | Crafter | MiniWorld |
|---|---|---|
| Observation | 64 × 64 RGB and wood count | 160 × 120 RGB |
| Learned part | Terrain classifier | Red box position |
| Scripted part | Route planning and crafting | Turn or walk toward box |
| Held-out outcome | First wooden pickaxe on 40/40, blind gatherer 22/40 | Red box reached on 20/20, random 4/20 |
| Verified here | Saved trials, standalone download, two demos, local desktop fixture | Pinned weights, saved scores and event logs only |

These are separate hybrid players. The MiniWorld audit reused its existing
[release](https://huggingface.co/ruslanmv/autoteach-miniworld-play/tree/8f6ebdda16ed59c427ca9804d65089bfbe8bb0a7).
Neither result measures transfer to another game.

The [shared student factory](student-factory.md) trains small action
models on CPU. The original linear Crafter student matched its teacher on 19 of 20
practice worlds. A separate DoorKey student solved all 80 rooms with
access to the full map. Both are private practice results.

## 1. Teach from code

Implement one trusted offline `GameAdapter` and an observation-to-action
function for the task. Reuse the app's `ControlLoop` for both teacher and
student. Decide what the student may observe, which actions it may issue,
the time budget, baselines, independent validation and final worlds and
success rule **before** collecting lessons. Review the game's distribution
and media rights separately. Keep game assets and datasets outside Git.

Choose which skill to learn. When the teacher needs memory, inventory or a map
that the student never sees, identical pictures can have contradictory labels.
Learn the visible subtask first and keep the rules explicit, as in
[Crafter](crafter-play.md). For discrete actions you can also try imitation.

`devtools/play/lessons.py` pairs each pre-action frame with the command sent
after the adapter's control limits. Pass an ordered map of class names to
complete controls. Each world is a single AutoTeach episode. Failed episodes
retain their outcome. A timeout in the controller, incomplete recording or
unmapped action prevents a complete dataset. Reserve validation, final and
demo worlds separately. Use a fresh data root per task to isolate AutoTeach
model history. Continuous steering and simultaneous controls need an explicit
encoding or a specialized trainer.

From the repository root, use the extracted ZIP folder as `PLAYER`.
The first command needs the Crafter environment. The second runs in the
project's PyTorch environment with access to the same data root.

```bash
export PYTHONPATH=src
python -m devtools.crafter.lessons collect --root .dev-data/crafter-imitation --teacher "$PLAYER"
python -m devtools.crafter.lessons train --root .dev-data/crafter-imitation
```

The public hybrid provided 942 labeled actions on 32 training worlds.
There were nine repeated frames, zero missing labels and one failed walk.
Those are collection diagnostics. They give no score for an imitation student.
The optional training command uses the existing offline AutoTeach trainer,
episode split and acceptance gate. For a passing candidate, call
`lessons.student(plan, bundle_dir)` in a local test loop with a fresh adapter.
Run the student on its own predictions and compare task outcomes against both
the teacher and simple baselines. If errors compound, ask the teacher for
corrections on practice states the student visits. Keep action imitation
separate from the published classifier and never reuse its final worlds.

## 2. Verify a frozen player

Each game has a short entry in `devtools/play/factory.py`. Declare the
task-specific success floor and minimum lead over the strongest baseline in
the experiment plan. After one final evaluation, record hashes for the frozen
weights and both manifests plus the candidate logs. For new tasks use
`records_digest([student_manifest, play_manifest, *logs])` on those paths.
The current checker supports paired binary outcomes. A time trial or continuous
score needs a reviewed scorer and its own tests.

Use the same play-package.v1 and play-events.v1 files as the runtime.
The checker reads data only. It never imports downloaded code or follows
the command in a manifest. Run against a full downloaded snapshot, including
the weights and play-events directory.

```bash
export PYTHONPATH=src
python -m devtools.play.factory check crafter "$PLAYER"
python -m devtools.play.factory check miniworld "$MINIWORLD_SNAPSHOT"
```

Register a trusted builder in `BUILDERS` to ship a standalone player. It must
reconstruct the local runtime and evidence from frozen files and package
only redistributable code. The Crafter builder requires the original training,
validation and final directories. It never reruns a benchmark. Omit
`--player` to generate a candidate ZIP. Supply it to check the reviewed
ZIP byte for byte against the rebuilt tree before distribution.

```bash
python -m devtools.play.factory build crafter .dev-data/crafter \
  --player "$ZIP" --out .dev-data/rebuilt-crafter
```

## 3. Release and verify

1. Back up the frozen model privately. Review the exact ZIP and a distinct
   30–60 second demonstration. Smoke-test an extracted copy outside the
   checkout. Use a new world and check that Stop releases the controls.
2. Coordinate with [AI Video Studio](https://github.com/ruslanmv/ai-video-studio).
   Hand over the model ID, weights digest, test report, separate demo, events
   and setup commands. Archive drafts privately. Review the two exact cuts,
   captions, thumbnails, voice and usage rights. Pin the approved video
   dataset commit in `devtools/model_store/standalone.py`. A Game Library
   decision grants no permission to upload to YouTube.
3. Add the public description in `devtools/games/standalone/<game>.json`.
   Stage a fresh directory with the admin command below. It checks the
   reviewed files, rebuilds the player and writes `factory.json` with SHA-256
   values. It cannot upload or approve a model.
4. After authorization, publish only that directory to the model repository
   using Git LFS for the weights, video and ZIP. Verify the author and
   committer as Ruslan Magana Vsevolodovna <contact@ruslanmv.com> before
   pushing. Verify anonymous downloads and replay the installed package.
5. Register the exact revisions. The command checks the pinned model, ZIP,
   play verdict, video metadata, both MP4s, captions and thumbnails. Add
   `--dry-run` to inspect the proposed entry. Refresh the benchmarks,
   [Game Scout](../devtools/next_games/README.md) and offline cover metadata.
   Review the website change in a PR to `ultimate`.
6. The app only runs locally reviewed adapters. Once a compatible app version
   is available, use the separate Model Store approval workflow for that
   pinned revision. Never run a remote Python file inside the desktop app.

```bash
python devtools/model_store/admin.py stage-player --game crafter \
  --root .dev-data/crafter --demo .dev-data/crafter/demo-hd \
  --player "$ZIP" --out .dev-data/crafter-hub
python -m devtools.games.register_standalone --game crafter \
  --revision c63a9e7ebab0e8a89f3f41e943451ab9fdf0da36 \
  --player-sha256 218990b7ca196e3949c3966708f321435f6b15492f3964265964fab6a0e6e04e \
  --video-revision ce83b858620f2f7ff06e7e702179d092d8522079
```

## Next transfer test

For the next offline RPG task, reuse the observation and episode interfaces.
Start with a short waypoint route. Compare a local policy trained from scratch
with one initialized from a second game, giving each the same target-game
examples and compute budget. Freeze both before testing on unseen maps.
Record arrival rate, collisions, falls, recovery time and manual interventions.
Report the difference on paired maps, including failures.
