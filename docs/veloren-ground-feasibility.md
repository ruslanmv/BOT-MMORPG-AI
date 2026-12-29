# Veloren ground lessons · feasibility before capture

Use our own loopback server and the existing Voxygen pilot. The pilot already has placement, camera direction, RGB frames and access to loaded terrain. Add an opt-in lesson mode with a higher-resolution picture and a small block sample around the feet, taken at the same tick. The ordinary picture player must never receive the sample. In Python, wait for a settled pose, trace three body-width paths, omit unknowns and write the Luanti records. Check the labels independently on simple terrain fixtures, then inspect 20 real, distinct local frames with their answers.

Budget estimate on a cold machine: 1–3 hours for dependencies and a client build, 2–4 hours for implementation and review, minutes for a sample after the server and renderer are ready. No training or GPU is necessary. A software renderer with a virtual screen can render the client more slowly. Main risks are availability of the matching Rust dependencies, loading gaps and camera-to-world alignment. A simulator-only illustration cannot validate capture.

## Local capture

Use the Veloren source revision printed by the installed `veloren-server-cli --version`. Build a fresh pilot using `devtools/veloren/pilot/patch_client.py` on a disposable checkout, with the game's Rust toolchain. The existing `pilot/build.sh` also applies that patch on Windows. The source checkout and game installation are separate. A sparse source checkout must include the icon and the silent placeholder at `assets/voxygen/audio/null.ogg`. If missing, copy those files from the matching game install before compiling. Do not reuse the older 160 × 90 pilot.

On Linux, set the three paths below for this computer. Use a display with a working graphics driver. For a CPU-only virtual display install Mesa's Vulkan software driver (Lavapipe) and Xvfb. Start `Xvfb :93 -screen 0 960x540x24 -nolisten tcp` in a separate terminal and set the following environment before running the build and capture. The ICD filename varies across Mesa releases. OpenGL context creation failed here. Software Vulkan worked.

```sh
export DISPLAY=:93 WGPU_BACKEND=vulkan LIBGL_ALWAYS_SOFTWARE=1
export VK_DRIVER_FILES=/usr/share/vulkan/icd.d/lvp_icd.json
export VK_ICD_FILENAMES="$VK_DRIVER_FILES"
export BOTMMO_VELOREN=/path/to/unpacked/game
export VELOREN_ASSETS="$BOTMMO_VELOREN/assets"
src=/path/to/matching/veloren/source
export CARGO_TARGET_DIR=/path/to/build
python devtools/veloren/pilot/patch_client.py "$src" --lesson-mesh-threads
(cd "$src" && cargo build --profile no_overflow -p veloren-voxygen --bin veloren-voxygen --no-default-features --features simd,shaderc-from-source)
export BOTMMO_VELOREN_PILOT="$CARGO_TARGET_DIR/no_overflow/veloren-voxygen"
python devtools/outdoor_obstacles/veloren_ground.py --pictures 20 --out .dev-data/nav_data/veloren/first
```

The recorder creates a temporary local server with the default map and a temporary helper. The sampling seed only changes camera poses. Another seed here does **not** make an independent test world. Keep captures from this neighborhood together in one data split. There is no remote host option.

Loaded blocks can precede their visible meshes. The pilot waits for rendered chunk data around the pose (within 10 m on each axis) and sets a 0.44 rad downward pitch for the lessons. Two successive stationary frames must agree on terrain at the requested pose. A first batch without the mesh check was rejected after visual inspection.

The recording mode sends a 33³ voxel cube from the local client's loaded terrain alongside the image. Veloren uses z for height. Relative angles are clockwise from the view, so −45° is left. For each of three offsets across a 0.6 m body, trace in 0.25 m increments with two blocks of headroom. Steps up one block and drops of exactly three blocks are allowed. Use the first obstacle and Luanti's distance cutoffs. Reject unknown terrain, ambiguous solid sprites, shallow water and distant hazards. All three directions must be labelled for a picture to be saved. Terrain is discarded after labelling.

Each accepted pose produces a 448 × 256 JPEG and three `tries.jsonl` rows with `file`, `label`, `rel`, `metres` and `at`. The latter is the position observed at capture in Veloren's native coordinates. Only a complete batch gets `done.json`. Inspect the log and retry in a new directory if the pilot stops or there are too few usable poses.

## CPU build and sample

The local matching Voxygen source (ec255cd9) compiled using the dev profile with dependency optimization disabled and system shaderc. The normal build instructions above use Veloren's faster no_overflow profile. On a two-core CPU quota the unoptimized software renderer exceeded eight minutes at startup. The recorder now gives a cold start up to 30 minutes and rejects missing meshes even if the voxel answers are available. The pilot log distinguishes the missing chunk from missing server data. This limit only concerns starting a local capture.

This machine had one background worker. Logs showed terrain work being submitted but never starting. For a **dedicated lesson build**, the optional `--lesson-mesh-threads` patch dispatches the same mesh work on separate threads. Veloren's existing cap on simultaneous terrain jobs still applies. On this machine the cap permits two. This flag affects the whole client build. Use a disposable checkout, keep it separate from the usual pilot, and run patch_client.py without the flag to restore the usual dispatch. The capture test build also printed mesh dispatch, start and completion messages for diagnosis. No gameplay, physics or terrain-generation code changed.

The [20 local examples and their labels](veloren-ground-sample/README.md) come from one neighborhood. Rooftops supply the drop examples. They do not measure performance on natural cliffs or independent worlds. The camera can sit behind the character, so the trace starts at the character's feet rather than at the bottom of the picture. Nearby terrain meshes are checked. Distant scenery, characters and props can still load late on slow machines. Dynamic entities are outside the block labels.

**Observed sample.** The instrumented pilot ran on Xvfb with Mesa Vulkan, two CPU cores of quota and no hardware GPU. With dedicated mesh dispatch, server startup through the twentieth picture took about four minutes after compilation. A local diagnostic wrapper used the same Server, Window and collect functions with sampling seed 41. It logged the available candidate poses before the run. The accepted batch has 20 distinct JPEGs from 20 distinct positions and 60 rows, with 28 open, 12 wall and 20 edge directions. I checked the pictures for missing foreground terrain, verified three directions per file and tested the geometry on fixtures. The labels come from voxel queries, with no independent walk down each ray.
