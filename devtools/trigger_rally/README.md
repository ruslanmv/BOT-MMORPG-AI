# Trigger Rally · Warm Up development drive

A scripted teacher drove the Cordo Kitcar through all four post-start
checkpoints in **73.8 simulated seconds** using Trigger Rally 0.6.6.1 vehicle
physics. The same speed controller with steering held at zero reached none.
This is one development course with access to the road map and exact car state.
It establishes a way to generate driving lessons. The [neural student](../../docs/trigger-rally-student.md) subsequently passed
10 of 10 new disturbance schedules here. The teacher and a simple steering
rule also passed all ten. Testing on unseen stages is still pending.

## Reproduce locally

Tested on Debian 13 x86-64, Python 3.12, Pillow 10.4, g++ 14, curl and dpkg-deb.
From the repository root in the project Python environment, run

```bash
export BOTMMO_DEV=1
python -m devtools.trigger_rally.fetch
python -m devtools.trigger_rally.smoke
python -m devtools.trigger_rally.build
python -m devtools.trigger_rally.teacher
```

Only `fetch` needs the network. It verifies one SHA-256-pinned Debian upstream
archive in memory and keeps only the source files needed for the build,
Warm Up's XML and three terrain images, and the Cordo vehicle XML. Seven
pinned Debian packages supply compiler headers and the TinyXML2 runtime.
Nothing is installed system-wide. Local files occupy about 6 MiB under
`.dev-data/trigger-rally/`. Run in a trusted checkout. Existing files must
match byte for byte. To rebuild with a different compiler, first move that
local directory aside. No game window, GPU or keyboard control is needed.

## Two separate checks

1. **Plan a road route.** The first of five mandatory checkpoints coincides
   with the start. Use A* on the white road bitmap to reach the next four
   centers in order. Disallow diagonal corner cutting. Sample the resulting
   path at most 0.5 m apart using the game's image flip, coordinate wrapping
   and rounding. Require zero off-road samples, the same checkpoint count as
   straight lines between centers, fewer off-road samples, and identical
   geometry on repeat.
2. **Drive the car.** In a fresh PSim process, apply the three-second braked
   countdown, then send steering, throttle and brake every 25 physics ticks
   (10 Hz). Aim 15 m ahead and target 14 m/s. Credit only the next checkpoint
   when the car center is strictly within 30 m. Stop on finish, automatic
   rollover recovery or 150 simulated seconds. Require identical metrics on
   repeat, all four checkpoints without a reset, adjusted time at most 85 s
   and more checkpoints than the no-steering control.

| Development check | Result | Comparison |
|---|---|---|
| Route length | 1,045.249 m | 985.634 m between centers |
| Off-road route samples | 0 / 2,178 | 705 / 1,973 between centers |
| Checkpoints after spawn | 4 / 4 | 0 / 4 without steering |
| Time at each checkpoint | 16.2, 31.0, 56.5, 73.8 s | Timed out at 150 s |
| Off-road driving time sampled at 10 Hz | 0 s | 140.4 s without steering |
| Automatic resets | 0 | 0 without steering |

Both repeat checks matched. On this shared CPU the planning check averaged
62 ms of process time and the scripted drive averaged 375 ms of wall time
over two runs, excluding planning and compilation. Timing varies with load.
The no-steering control isolates steering's effect. It does not compare the
teacher to another competent driver.

## Scope of the simulation

`build.py` combines the upstream PSim engine, rigid body and vehicle code
with the upstream height smoothing, terrain contact, road surface and
friction calculations. It removes visual model loading in memory and adds a
headless terrain constructor. `drive.cpp` uses the pinned level's spawn,
orientation, gravity and scales. The game's vehicle picker ignores Warm Up's
legacy Seat field. This check chooses the bundled Cordo Kitcar explicitly.

The teacher sees privileged coordinates, heading, velocity and yaw rate.
The full race UI, event manager, rendering and audio are absent. Python scores
the car center at 10 Hz and estimates the penalty as 2.5 × sampled off-road
seconds, including an unfinished excursion. Short deviations between samples
can go unobserved. These are development measurements, not official game
scores. Repeating one fixed-seed drive checks reproducibility only. No other
course was evaluated.

## Credits and rights

[Trigger Rally](https://sourceforge.net/projects/trigger-rally/files/), Warm Up
by Richard Langridge. Original simulation contributors include Jasmine
Langridge, Richard Langridge and Emanuele Sorce. The
[Debian copyright record](https://metadata.ftp-master.debian.org/changelogs/main/t/trigger-rally/trigger-rally_0.6.6.1-4_copyright)
lists GPL-2.0-or-later for the game and stock data with exceptions for
individual assets. The local C++ adapter uses GPL-2.0-only. Keep the
downloaded sources, binary and assets private and out of Git. Check licenses
and credits on the exact media before distributing a video.

- [Pinned upstream source archive](https://deb.debian.org/debian/pool/main/t/trigger-rally/trigger-rally_0.6.6.1.orig.tar.gz)
- [PSim sources](https://sources.debian.org/src/trigger-rally/0.6.6.1-4/src/PSim/), [checkpoint logic](https://sources.debian.org/src/trigger-rally/0.6.6.1-4/src/Trigger/game.cpp/), [penalty multiplier](https://sources.debian.org/src/trigger-rally/0.6.6.1-4/src/include/main.h/), [terrain lookup](https://sources.debian.org/src/trigger-rally/0.6.6.1-4/src/include/render.h/)
