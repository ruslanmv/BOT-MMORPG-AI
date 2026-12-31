# Dust Racing 2D in the private Game Model Factory

**Question.** Can a small neural network finish a lap on an unfamiliar circuit?
The [protocol](dust-racing-2d.md) sets the split and time limit. See the
[measured results](dust-racing-results.md) for what happened.

### What the player learned

The game gives us the car's pose, speed and ordered checkpoint coordinates.
At each decision we compute heading error and its magnitude, speed, change
in yaw, distance to the checkpoint, and the next bend and its magnitude.
Track names, scores and future frames never enter the network. The student
runs two 32-unit ReLU layers and chooses one of three steering directions
and one of three pedal actions. Both decisions come from its 1,510 learned
coefficients. The app uses NumPy and JSON. PyTorch is only for training.

A script demonstrates each of eight teaching circuits twice. In the second
drive occasional forced turns put the car in unfamiliar positions. The label
is what the script would have done from the state we actually reached.
We retain the last action of each lap. We reflect the inputs and swap left
and right to balance turns. The first student overshot a bend on Western
Valley. We kept the recorded states and steering and taught the next student
to slow down sooner at sharp turns. The original, unchanged demonstrator
remains the teacher in the comparison. The app has no scripted driving fallback.

This is a local time trial with the stock car in the game's own engine.
Our source adapter chooses a track, skips the menu and start lights, reads
telemetry and sends controls through a child process. The game handles
steering, contact, off-track detection, checkpoints and the finish line.
It updates at a nominal 60 ticks per second. The in-game clock adds an
integer 16 ms per tick, so its display differs slightly from ticks / 60.
We sample every two ticks. The reported time off track estimates the duration
by counting two ticks for each off-track sample. No desktop keys are sent.

### Private build for reviewers

This integration currently needs a **Linux x86-64 source checkout**. It does
not ship with the Windows download. Install the game separately for normal
play. To connect the student, build the local time-trial version below.
A stock binary lacks its telemetry interface. Use a trusted private working
directory, a display or Xvfb and the Debian 13 packages listed at the top
of [build.py](../devtools/dust_racing/build.py). The engine manifest checks
for accidental changes. It cannot authenticate an untrusted executable.

```bash
export BOTMMO_DEV=1
export BOTMMO_FACTORY_HOME="$PWD/.dev-data/factory"
export BOTMMO_FACTORY_APP_ROOT="$PWD/.dev-data"
export BOTMMO_DUST_ENGINE="$PWD/.dev-data/dust-racing/dustrac-game"
export PYTHONPATH="$PWD/src:$PWD"
python -m devtools.dust_racing.build --fetch
python -m devtools.dust_racing.build
./factory register dust_racing
```

The first build downloads pinned game sources and SDK packages. Later steps
run offline. For automated checks on Xvfb set `BOTMMO_DUST_HEADLESS=1`.
To teach a new version, select a **fresh** factory home and run these steps.
The training configuration uses the CPU, seed 614, AdamW and 50 epochs.

```bash
./factory validate dust_racing
./factory teach dust_racing
./factory train dust_racing
```

### Verify the reviewed student in Play

Restore the exact private archive into `$BOTMMO_FACTORY_HOME/dust_racing`.
Keep it separate from a new training run. The scoring command checks the
archived comparison only. Rebuilding locally can change the binary digest.
The video handoff records whether the engine matches the one we tested.

```bash
./factory benchmark dust_racing
./factory export dust_racing
./factory verify-play dust_racing
./factory prepare-video dust_racing
```

A passing export places just the reviewed weights and score in
`factory-previews/dust_racing` under the app data root. Start the app from
the same environment with that data root. Open **My models**, choose the
Dust Racing 2D practice card and press **Play**. **Stop** ends the child
process. Missing files, an unavailable engine or changed weights hide the
preview. Play only uses the eight teaching tracks. The verification checks
authentication, a moving view, a completed Ring lap and Stop on Infinity.

The last command writes a private brief. For a fresh practice recording
use a 1280×720 display at scale 1, FFmpeg and a new output file.

```bash
python -m devtools.dust_racing.capture "$BOTMMO_FACTORY_HOME/dust_racing" infinity "$BOTMMO_FACTORY_HOME/infinity.mp4"
```

The MP4 is silent and has one native render per decision at 30 fps. A JSON
sidecar records controls and the student hash. Keep these out of Git. The
five comparison circuits are spent. Do not re-run them for footage.

### Credits and release boundary

[Dust Racing 2D](https://github.com/juzzlin/DustRacing2D) by Jussi Lind
and contributors, [Debian source](https://deb.debian.org/debian/pool/main/d/dustrac/).
Check the upstream GPL and Creative Commons attribution and share-alike
terms for the exact material before release. No game files, models, private
logs, music or public download listing are part of this PR. No change to
the public game count. The owner reviews the exact model and cut separately.

For the reviewer with access to the private model backup, the restore key is
`models/fc14c7e895c8a1ab/` at revision `18aef150b9b070edfdaaf4d1094506d909ab9257`.
Restore its eight files with the original names. Do not copy the weights
or training data into Git.
