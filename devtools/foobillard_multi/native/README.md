# Five-ball practice engine

On Linux with Python 3.9+ and GCC, use the [same verified Debian source
archive as last-nine](../../foobillard/native/README.md). From the repository root run

```sh
python3 devtools/foobillard_multi/native/build.py \
  "$HOME/Downloads/foobillardplus_3.43~svn170+dfsg.orig.tar.xz" \
  --output .dev-data/multi-shot
python3 devtools/foobillard_multi/native/check.py .dev-data/multi-shot
```

This runs one centered, horizontal shot using the original FooBillard++
seven-foot table, 8-ball rack, collisions, friction and pockets. The harness
selects balls by number because the upstream rack randomizes their indices.
No installed game window, network, display or desktop input is required.
The caller scores each shot under its practice rules. The helper does not
run a match. Keep the executable out of Git and model bundles. The harness
is GPL-2.0-only. See the [credits and terms](../../foobillard/native/README.md#license).

## One independent shot per line

Send five x/y pairs in metres (white cue 0, yellow 1, blue 2, violet 4,
black 8), angle in radians from +x towards +y, then power from 0 to 1.
The origin is the center of the cloth. Both centers and rails use the
[last-nine coordinates](../../foobillard/native/README.md#protocol).

```sh
echo '-0.3 0 0 0 -.3 .5 0 .45 .35 -.41 0 .31' | .dev-data/multi-shot
```

Read the first ball number hit (−1 for none), then five statuses and five
final x/y pairs in the same order. Status −1 means still on the table,
−2 means gone without a pocket, and 0–5 indicate the actual pocket. The
example begins with `1 -1 0 -1 -1 -1`. A removed ball keeps its last
visible x/y. With `--trace` the line continues with groups of ten numbers
for the x/y pairs, from the initial positions at 50 Hz, up to 750 frames.

The engine runs at 100 Hz. Tiny opposite velocities can persist due to
residual spin. At 15 seconds accept a moving ball only if it travelled
under 1 mm total in the last second, is slower than the engine's 10 mm/s
slide threshold, and is outside all pockets. Invalid or unsettled shots
stop the process with a nonzero code. Reject that batch.

The native checks require all four target IDs to be reported in their
proper slot, distinguish first contact from the ball pocketed on a
combination, check a scratch, idle shot, miss and residual spin, prove
tracing preserves outcomes, and reject malformed or overlapping inputs.
These fixed fixtures are separate from training and scoring.
