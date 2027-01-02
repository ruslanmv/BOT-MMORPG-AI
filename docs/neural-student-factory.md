# Release the student

**A script demonstrates a task. A trained neural network chooses the moves in
the final player.** A teacher can also serve as an opponent or a baseline.
Keep its code, routes, recordings and decisions out of every student download.
Preserve existing releases under their actual labels.

## What qualifies

- The in-app adapter supplies observations, legal control codes, timing,
  cancellation and game-specific features. An installed model scores every
  control and the app sends the winning action. A script must never take over.
- Begin with a small network and measure play, CPU latency and memory. Add
  a CNN for raw images or a causal Transformer for longer sequences when
  evidence on development worlds supports it. Record the real architecture
  and observed inputs. A file extension never establishes the model type.
- These two tasks use independent networks with a 32-unit tanh hidden layer.
  Each candidate action gets a score from the same network. Training uses
  cross-entropy over all actions. There is no replay or lookup at inference.
  Crafter uses a frozen terrain classifier, current wood and local geometry.
  MiniGrid sees the entire symbolic map including paths. Neither experiment
  demonstrates vision-only transfer, an end-to-end network or a Transformer.
- Count a player toward 100 after the tested student is downloadable from
  Hugging Face and works via Play on a fresh install. Keep rule-only bots,
  picture classifiers, offline practice builds and multiple versions of one
  skill out of that total.

## Developer workflow

Read the [practice plan](neural-students-task.md) first. Use a new plan and
fresh test worlds for every new comparison. Never edit a frozen plan or
rerun a scored comparison. Use the existing project environment with
`src` on PYTHONPATH. Both pilots use Python 3.12 and NumPy 1.26.4.
Install the local game and pygame separately. Crafter uses version 1.8.3,
MiniGrid uses version 2.3.1 with Gymnasium 0.29.1. No GPU is required.

1. Get owner approval for the plan. Record its full SHA-256. Commit the
   rule first. Use the original private Crafter context recordings and
   the original terrain checkpoint. Collect MiniGrid examples only from
   its approved training rooms. Keep complete episodes including failures.
2. Run the command for each approved experiment in an empty output folder.
   Below, PLAN_HASH stands for the approved hash. Use the exact paths to
   the recordings root and the folder containing the frozen model.pth.

```bash
python -m devtools.play.neural_students train crafter WORK/crafter --approved-plan PLAN_HASH --data RECORDINGS --teacher TERRAIN
python -m devtools.play.neural_students train minigrid WORK/minigrid --approved-plan PLAN_HASH
```

3. Save a private backup after training. Use the commands below for each
   GAME and its matching folder. Review development failures before the
   freeze. The development command checks the reloaded network.

```bash
python -m devtools.play.neural_students dev GAME WORK/GAME
python -m devtools.play.neural_students freeze GAME WORK/GAME
```

4. Commit a map from game ID to the full contents of each `freeze.json`
   in `devtools/play/neural_freeze.json` before evaluation. This file
   contains hashes and versions only. Use `git add -f` for that one file.
   Run `python -m devtools.play.neural_students check GAME WORK/GAME`
   once. The command keeps previously completed pairs after an interruption.
   The report counts every death, timeout and failure. Save the evidence to
   the same private backup. A failure stays archived.
5. For a passing practice player, review all evidence. Pin the pair of SHA-256
   digests of `student.json` and `report.json`, in that order, in
   `neural_preview.PINS`. Review the changes in a PR. Verify the scores
   from the saved evidence, then stage the two data files on the test PC.

```bash
python -m devtools.play.neural_release verify GAME WORK/GAME
python -m devtools.play.neural_release stage GAME WORK/GAME --data-root TEST_DATA
python -m devtools.play.neural_release check-export GAME TEST_DATA/neural-previews/GAME
```

The test app uses `TEST_DATA` as `MODELHUB_DATA_ROOT`. Restart it, open
**ModelHub → My models**, choose the game and press **Play**. Try **Stop**
during startup and playback. The app checks the pinned model and matching
passing report again at Play. Only installed games with verified students
appear. The two preview IDs have their own unscored demonstration worlds.

## Private Hugging Face archive

The developer machine needs its own authorized HF_TOKEN. Never put it in
a download or on a player's PC. Use the owner's existing private dataset
`ruslanmv/bot-mmorpg-ai-backups`. In a clean up-to-date checkout, run

```bash
python -m devtools.play.neural_hub prepare GAME WORK/GAME BACKUP_CHECKOUT
```

This stages files on disk without pushing. Check the index diff, the
dataset privacy and remote revision before committing only the new model
folder and index in the dataset checkout. Use the approved author and
committer. Keep all older entries. Fetch the exact revision and verify
the downloaded bytes. Use this same process to add completed evidence.

A reviewer with access and the Hub client can install an already reviewed
pair from an immutable dataset revision. This command downloads only the
two data files. It cannot register an unreviewed player.

```bash
python -m devtools.play.neural_hub fetch GAME REVISION --data-root TEST_DATA
```

## Public release

The private dataset is a backup. A public release also needs a fresh
evaluation, rights clearance, app integration, the approved store entry,
the verified Hub revision, evidence, and a tutorial using that exact
student. Test Download, Play, Stop and restart on a clean Windows install.
A model card should name the game version, architecture, required inputs,
limitations, failure count, dependencies and score. Do not copy the
teacher or a previous student's score or video. Show the owner the new
video before publication. Keep the existing code and model approvals in
force. This workflow does not modify the public registry or install a game.
