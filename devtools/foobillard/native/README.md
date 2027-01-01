# Last-nine engine for offline practice

Build on Linux with Python 3.9+ (with lzma) and GCC. Use the original
[Debian source archive](https://deb.debian.org/debian/pool/main/f/foobillardplus/foobillardplus_3.43~svn170+dfsg.orig.tar.xz).
You can check its digest against the
[Debian source descriptor](https://deb.debian.org/debian/pool/main/f/foobillardplus/foobillardplus_3.43~svn170+dfsg-7.dsc).

From the repository root, put the downloaded archive outside Git and run

```sh
python3 devtools/foobillard/native/build.py \
  "$HOME/Downloads/foobillardplus_3.43~svn170+dfsg.orig.tar.xz" \
  --output .dev-data/foobillard-shot
python3 devtools/foobillard/native/check.py .dev-data/foobillard-shot
```

The build verifies SHA-256 before unpacking a small allowlist. It compiles
the original `billard.c`, `billmove.c` and `vmath.c` with `shot.c`. Temporary
SDL and GL headers supply the one graphics type required for compilation.
The original code handles table construction, collisions, friction and
pockets. No display, sound, internet or desktop input is needed for play.
This tests one center-ball stroke on a seven-foot table, without jump shots.
A legal win needs contact, a pocketed nine and no scratch. This harness
implements that condition using the engine's shot events. It does not run
a whole rack or the upstream graphical interface.

## Protocol

Send a line for each independent shot, with six space-separated numbers

```text
cue_x cue_y nine_x nine_y angle_radians power
```

The table center is the origin. The x and y rails are at ±0.5334 and
±1.0668 metres. Both ball centers must be at least one radius (0.028575 m)
inside the rails, without overlap. Angle increases from +x towards +y.
Power from 0 to 1 sets initial speed from 0 to 7 m/s. Example

```sh
echo '-0.3 0 0 0 0 0.3' | .dev-data/foobillard-shot
```

Read one line per shot

```text
potted scratch contact cue_x cue_y nine_x nine_y pocket
```

The first three fields are flags. Pocket indices in upstream order are
right side (0), left side (1), top right (2), top left (3), bottom left (4)
and bottom right (5), with +y pointing up. A miss returns −1. A removed
ball keeps its last visible coordinates. With `--trace`, the same line
continues with groups of four coordinates, cue x/y then nine x/y, starting
at the initial positions and sampled every two physics ticks (50 Hz).
The cap is 750 frames. At 15 seconds any ball still moving at 1 mm/s or
more, or in the process of falling, fails the shot check. The tolerance
handles tiny residual oscillations in the rolling integrator. Invalid input
or an unsettled shot stops the process with a nonzero exit code. Never
count such errors as valid attempts.

## Engineering checks

Require all six straight-in shots to pot in the correct pockets. Check a
scratch, a miss, an idle stroke, and a regression layout with residual spin.
The same shot must return identical output after other shots. Tracing must
preserve outcomes. Nonfinite, overlapping, out-of-bounds, malformed and
oversized requests must be rejected. These fixtures never enter the
training or final evaluation splits.

## License

The harness in `shot.c` is GPL-2.0-only to match the upstream engine. Keep
the locally built executable out of Git and model downloads. Distributing
that executable would require the corresponding GPL source and notices.
See the [upstream and Debian credits](https://metadata.ftp-master.debian.org/changelogs/main/f/foobillardplus/foobillardplus_3.43~svn170+dfsg-7_copyright).
