# Veloren ground lessons · feasibility before capture

Use our own loopback server and the existing Voxygen pilot. The pilot already has placement, camera direction, RGB frames and access to loaded terrain. Add an opt-in lesson mode with a higher-resolution picture and a small block sample around the feet, taken at the same tick. The ordinary picture player must never receive the sample. In Python, wait for a settled pose, trace three body-width paths, omit unknowns and write the Luanti records. Check the labels independently on simple terrain fixtures, then inspect 20 real, distinct local frames with their answers.

Budget estimate on a cold machine: 1–3 hours for dependencies and a client build, 2–4 hours for implementation and review, minutes for a sample after the server and renderer are ready. No training or GPU is necessary. A software OpenGL driver with a virtual screen can render the client more slowly. Main risks are availability of the matching Rust dependencies, loading gaps and camera-to-world alignment. A simulator-only illustration cannot validate capture.

## Local capture

Use the Veloren source revision printed by the installed `veloren-server-cli --version`. Build a fresh pilot using `devtools/veloren/pilot/patch_client.py` on a disposable checkout, with the game's Rust toolchain. The existing `pilot/build.sh` also applies that patch on Windows. The source checkout and game installation are separate. A sparse source checkout must include the icon and the silent placeholder at `assets/voxygen/audio/null.ogg`. If missing, copy those files from the matching game install before compiling. Do not reuse the older 160 × 90 pilot.

On Linux, set the three paths below for this computer. Use a display with a working OpenGL driver. For a CPU-only virtual display, start `Xvfb :93 -screen 0 960x540x24 -nolisten tcp` in a separate terminal and export `DISPLAY=:93 LIBGL_ALWAYS_SOFTWARE=1 WGPU_BACKEND=gl`.

```sh
export BOTMMO_VELOREN=/path/to/unpacked/game
export VELOREN_ASSETS="$BOTMMO_VELOREN/assets"
src=/path/to/matching/veloren/source
export CARGO_TARGET_DIR=/path/to/build
python devtools/veloren/pilot/patch_client.py "$src"
(cd "$src" && cargo build --profile no_overflow -p veloren-voxygen --bin veloren-voxygen --no-default-features --features simd,shaderc-from-source)
export BOTMMO_VELOREN_PILOT="$CARGO_TARGET_DIR/no_overflow/veloren-voxygen"
python devtools/outdoor_obstacles/veloren_ground.py --pictures 20 --out .dev-data/nav_data/veloren/first
```

The recorder creates a temporary local server with the default map and a temporary helper. The sampling seed only changes camera poses. Another seed here does **not** make an independent test world. Keep captures from this neighborhood together in one data split. There is no remote host option.

The recording mode sends a 33³ voxel cube from the local client's loaded terrain alongside the image. Veloren uses z for height. Relative angles are clockwise from the view, so −45° is left. For each of three offsets across a 0.6 m body, trace in 0.25 m increments with two blocks of headroom. Steps up one block and drops of exactly three blocks are allowed. Use the first obstacle and Luanti's distance cutoffs. Reject unknown terrain, ambiguous solid sprites, shallow water and distant hazards. All three directions must be labelled for a picture to be saved. Terrain is discarded after labelling.

Each accepted pose produces a 448 × 256 JPEG and three `tries.jsonl` rows with `file`, `label`, `rel`, `metres` and `at`. The latter is the position observed at capture in Veloren's native coordinates. Only a complete batch gets `done.json`. Inspect the log and retry in a new directory if the pilot stops or there are too few usable poses.
