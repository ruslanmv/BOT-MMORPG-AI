# Blobby Volley 2 · private model factory

For the second student see the [attack results and restore instructions](blobby-volley-v2-results.md). Both students failed. The guide below covers version one.

[Protocol](blobby-volley-task.md) · [Results and limitations](blobby-volley-results.md)

The student failed its one-time test. Keep it out of the public catalog and
the ordinary Play list. Use the existing score for review. The factory reads
the archived report and never launches a final match from the CLI.

## What makes the decisions

The local bridge runs the original Blobby Volley 2 DuelMatch physics, default
rules and stock Lua opponent at 75 ticks per simulated second. The opponent's
startup wait is removed and random sources are seeded. The game supplies
positions, velocities, serving side, touch count and rally state. The driver
reflects right-side observations into left-side coordinates and estimates
ball positions at two contact heights. The estimates ignore future player
hits and net rebounds. The network gets 33 numbers, with no opponent name,
score, seed, match time, scripts or future observations.

The teacher demonstrates a short jump, a second jump near the net and
a defensive return. The student is a CPU multilayer perceptron with two
64-unit ReLU layers, three movement logits and two jump logits. PyTorch
fits 6,661 parameters with AdamW and two cross-entropy losses over 65
epochs. Sampling gives extra weight to serves and setups. NumPy executes
the learned policy in Play. Only the game engine controls actual results.
This tests structured observations, not recognition from video.

## Review on Debian 13 x86-64

Use a trusted checkout. Install the game separately for normal play.
For the private renderer use Debian blobby-data 1.1.1+ds-1. Set
`BOTMMO_BLOBBY_ART` to the directory containing the original
`backgrounds.zip` and `gfx.zip`. For building, see the dependencies
in [build.py](../devtools/blobby_volley/build.py). The reviewed Linux
binary digest and Lua manifest are pinned. A different toolchain can
yield an incompatible executable. Never replace a digest just to skip a check.

```bash
export BOTMMO_DEV=1 PYTHONPATH="$PWD/src:$PWD"
export BOTMMO_FACTORY_HOME="$PWD/.dev-data/factory"
export BOTMMO_FACTORY_APP_ROOT="$PWD/.dev-data"
export BOTMMO_BLOBBY_ENGINE="$PWD/.dev-data/blobby-volley/blobby-play"
export BOTMMO_BLOBBY_ART=/usr/share/blobby
python -m devtools.blobby_volley.build --fetch
python -m devtools.blobby_volley.build
```

The first build step fetches pinned inputs. The rest runs locally.
In a fresh factory home the training commands are

```bash
./factory register blobby_volley
./factory validate blobby_volley
./factory teach blobby_volley
./factory train blobby_volley
```

Training checks only Union. Passing that check is necessary for evaluation.
It does not unlock Play. For evidence review, restore the frozen private archive
`4a402224675c413d` under a separate `$BOTMMO_FACTORY_HOME/blobby_volley`.
Run `./factory benchmark blobby_volley` and expect exit 1 and verdict
`FAIL`. The output contains four complete score tables and an exhibition.
The normal `export`, `verify-play` and `prepare-video` stages stay blocked.
Do not add this candidate to `PINS`. The developer integration check used
a temporary test fixture. It is not a distributable game package.

For a **private failure analysis** from the original frozen student, capture
a practice game only. Use a fresh path and local FFmpeg.

```bash
python -m devtools.blobby_volley.capture "$BOTMMO_FACTORY_HOME/blobby_volley" "$BOTMMO_FACTORY_HOME/practice.mp4" --seed 17
```

The 800×600 reconstruction uses original art and a custom scoreboard,
sampled at 30 fps from the simulation. The accompanying JSON binds the
student, game settings, point times and output digest. Keep media, logs,
game files and weights outside Git. Credit the [original developers](https://github.com/danielknobe/blobbyvolley2)
and check the exact assets and [Debian copyright](https://metadata.ftp-master.debian.org/changelogs/main/b/blobby/unstable_copyright)
before considering any distribution. The factory classifies this as research only.
