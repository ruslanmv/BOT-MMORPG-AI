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

Games with a driver so far:

| Game | What is recorded | Result |
|---|---|---|
| Widelands | unseen test maps of each land type, camera panning smoothly | 900 frames, 100% distinct; AI matched the map type in 100/152 answers |
| FlightGear | 2 airports never used before, scripted classical pilot banking left/level/right, chase view. FlightGear renders ~13 fps here, so the sim runs at 0.5x and is captured at 15 fps; at 30 fps playback that is real game speed | 900 frames, 100% distinct; AI matched the true bank in 94/96 clear answers |
| SuperTuxKart | 2 tracks the kart model never trained on, our kart driven by the game's AI among 5 rivals. pystk2 renders off-screen, so `stk_capture.py` steps the game 1/30 s per frame (frame-stepped game time, not wall clock) | 900 frames, 100% distinct; AI matched "kart close / clear" in 85/147 clear answers (58%, below its 72% fresh-test score) | Add a game by writing a `drive_<game>()` that starts it on the given
display and calls `record()` for each segment.
