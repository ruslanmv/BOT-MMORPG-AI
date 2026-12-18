# Showcase worker (development only)

Makes a **smooth 30 fps presentation video** of a published model for the Game Library,
separate from everything else:

| | Evidence video (factory) | Showcase video (this worker) |
|---|---|---|
| Made by | `devtools/sim_games/factory.py`, automatically | `devtools/showcase/showcase.py`, run on its own |
| Pictures | the fresh **test pictures** (a few per second) | **live gameplay** recorded at 30 fps with FFmpeg |
| Purpose | proof the model works on new data | a clean reference video for people |
| Where | `evidence.mp4` in the model repo + dataset root | `showcase/<model>.mp4` + `.json` in `ruslanmv/bot-mmorpg-ai-videos` |

The worker never changes the factory, the evidence videos or a model.

```bash
python3 devtools/showcase/showcase.py make widelands --repo ruslanmv/autoteach-widelands-world --seconds 30
python3 devtools/showcase/showcase.py upload .dev-data/showcase/autoteach-widelands-world
```

Rules (from AI Video Studio's media guide): native 1280x720 (never upscaled), H.264
yuv420p, +faststart, exactly `seconds x 30` frames checked with ffprobe, the recording clock
is real time, and a capture with fewer than 85% distinct frames is marked "not smooth" and
not uploaded. `showcase.json` (schema `showcase.v1`) records the model hash, each recorded
segment, the AI's answers and how many matched the truth.

All 17 published models have a showcase video (each 900 frames, QA passed). "AI right"
counts the AI's answers (5 a second, smoothed over 1 s) that match the game's own truth,
only where the truth is clear-cut.

| Game | How it is recorded | AI right |
|---|---|---|
| Widelands | live, unseen maps of each land type, camera panning | 100/152 |
| FlightGear | live, 2 new airports, scripted pilot banks left/level/right; sim at 0.5x captured at 15 fps = real speed | 94/96 |
| SuperTuxKart | frame-stepped 1/30 s, 2 unseen tracks, game AI racing 5 rivals | 85/147 |
| Flare | live, saved character walks and opens each panel (640x480 window) | 127/127 |
| SuperTux | live, one unseen level per world, Tux runs and jumps (800x600) | 100/150 |
| Luanti | live, 2 new worlds, walking and hopping; truth = the game's own raycast (800x450) | 42/128 |
| OpenTTD | live, a new random map per climate, camera scrolling (1024x768) | 122/152 |
| Endless Sky | live, unseen star system: landed, info, take-off, flying, galaxy map (1600x900) | 99/99 |
| CarRacing | frame-stepped game time, new tracks (600x400; model sees its 96x84 view) | 99/134 |
| LunarLander | frame-stepped, game's autopilot with drift (600x400) | 147/148 |
| highway-env | frame-stepped at 30 Hz (1280x320; model sees 600x150) | 133/150 |
| MetaDrive | frame-stepped 50 Hz physics, IDM driver in traffic (camera 1280x720; model sees 160x90) | 124/127 |
| Knights Archers Zombies | frame-stepped; game runs at 15 steps/s, each shown 2 frames | 129/134 |
| ViZDoom | 1 tic per frame (0.86x speed), rendered 320x240 shown 3x with sharp pixels | 79/116 |
| Miniworld | step-based, each move shown 3 frames (960x720; model sees 160x120) | 76/106 |
| Crafter | turn-based, each move shown 5 frames (720x720; model sees 128x128) | 124/150 |
| NetHack | turn-based, each turn shown 10 frames | 111/121 |

New seeds, maps, levels and worlds are used, never the training or test ones. Games that
run in Python use `gym_capture.py` (the test-world venv) and SuperTuxKart uses
`stk_capture.py` (pystk2 venv); the desktop games are recorded live with FFmpeg x11grab.

## Clean presentation capture for AI Video Studio (`--clean`)

`showcase.py make <game> --repo <approved repo> --clean --seconds 60` writes, in
`.dev-data/presentation/<repo-name>/`, what a tutorial needs (contract:
`docs/video-tutorials-handoff.md` section 2), and changes nothing else:

- `<repo-name>.mp4`: the clean game picture, 30 fps, 1280x720 native, H.264 yuv420p, CRF 18, no overlay
- `<repo-name>.events.jsonl` (`presentation-events.v1`): every frame's answer from the **approved**
  weights (revision and hash from the approved list; a mismatch stops the run) and the truth from the
  training-label rule
- `<repo-name>.json` (`presentation-capture.v1`): game, version, level, seed, driver, timing, counters, hashes

Check before any upload: `video-studio-models check-presentation <mp4> <json>` (in AI Video Studio).
Publishing to `bot-mmorpg-ai-videos/presentation/` needs the owner's approval.

| Game | Result |
|---|---|
| FlightGear (`autoteach-flightgear-bank`) | KHWD morning, scripted pilot, 1800 frames; FlightGear 2020.3 has no fixed-step mode, so the sim ran at 0.25x and was grabbed 7.5 times a second = 1/30 s of game time per frame (measured 59.8 game seconds). Studio check: ok, 149/150 distinct in 5 s (1741/1800 overall). 1122/1141 scored frames right; 18 confident mistakes. |

## Smaller files

`showcase.py compress <dir> [--crf 26] [--preset slower]` re-encodes a video smaller and
keeps the original next to it (`showcase-original.mp4`); `upload` then also stores the
original under `showcase/originals/`, so a different encode can be made later from it.
The manifest records both files' sizes and hashes, the exact FFmpeg command and the SSIM
against the original.

| Video | Original (CRF 20) | Compressed | SSIM |
|---|---|---|---|
| SuperTuxKart | 68.0 MB | 19.5 MB (CRF 28) | 0.904 |
| OpenTTD | 26.3 MB | 10.0 MB (CRF 26) | 0.957 |

To add a game: write a `drive_<game>()` in `showcase.py` (desktop game) or a `Game` class
in `gym_capture.py` (Python game) and register it in `DRIVERS`.
