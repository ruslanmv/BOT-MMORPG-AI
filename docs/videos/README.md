# 🎬 Tutorial videos

Short clips you can use in tutorials. Everything here was recorded from the real app
and the real published models.

| Video | What you see |
|---|---|
| [tutorial-download-and-try-model.mp4](tutorial-download-and-try-model.mp4) | **ModelHub → Download models → 🧪 Test worlds → Flare → Download → Try it.** The model says "Inventory, very sure". 29 s. |
| [metadrive-demo.mp4](metadrive-demo.mp4) · [GIF preview](metadrive-demo.gif) | **One minute (64 s) of driving** on a new map the MetaDrive model (version 2) never saw: "car close" or "road clear" on every frame. ✓ = the game agrees, grey = a car 12-40 m away (not scored). **467 of 574** scored frames right (version 1 got 306). |
| [flightgear-demo.mp4](flightgear-demo.mp4) · [GIF preview](flightgear-demo.gif) | **One minute of flying** in FlightGear at airports and times of day the model never saw: bank left, level or bank right on every frame. **208 of 236** scored frames right. |
| [supertuxkart-demo.mp4](supertuxkart-demo.mp4) · [GIF preview](supertuxkart-demo.gif) | **One minute of racing** on Cocoa Temple, a SuperTuxKart track the model never saw: "kart close" or "clear" on every frame. **225 of 280** scored frames right. |
| [flightgear-pilot.mp4](flightgear-pilot.mp4) · [GIF](flightgear-pilot.gif) | **The AI flies the plane.** After each gust it looks at the picture and moves the wings back to level. At an airport it never saw it got back to level in **6 of 6** rounds (hands off: 2 of 6). 18 s. |
| [flare-demo.mp4](flare-demo.mp4) · [GIF](flare-demo.gif) | The Flare model on a **new play session**: which screen is open. 42 of 42 right. |

<p align="center"><img src="metadrive-demo.gif" width="480" alt="MetaDrive model answering live"> <img src="flare-demo.gif" width="480" alt="Flare model answering live"></p>

The MetaDrive score is honest: the start of this drive is a traffic jam, the hardest
part, so you will see red ✗ frames there; later it is almost always right.

## Make them again

```bash
# model clips (exact published models from Hugging Face, fresh recordings)
.venv/bin/python devtools/sim_games/demo_video.py metadrive md-demo \
    ruslanmv/autoteach-metadrive-traffic docs/videos/metadrive-demo \
    --title "MetaDrive · is a car close? (new map, never seen)" --all-frames --frames 700 --fps 11 --width 800
ffmpeg -ss 20 -t 15 -i docs/videos/metadrive-demo.mp4 -vf "fps=6,scale=480:-1" docs/videos/metadrive-demo.gif  # preview
.venv/bin/python devtools/sim_games/demo_video.py flare flare-verify \
    ruslanmv/autoteach-flare-screens docs/videos/flare-demo --title "Flare · which screen is open?" --frames 42 --fps 2 --width 800

.venv/bin/python devtools/sim_games/demo_video.py flightgear fg-test \
    ruslanmv/autoteach-flightgear-bank docs/videos/flightgear-demo \
    --title "FlightGear · banking left, level or right? (new airports)" --all-frames --frames 360 --fps 6 --width 800

# app tutorial: start an AutoTeach sidecar, then record with Playwright
node devtools/sim_games/tutorial_video.js http://127.0.0.1:PORT TOKEN "$PWD" docs/results/img/flare-inventory.jpg /tmp/videos
ffmpeg -i /tmp/videos/*.webm -c:v libx264 -pix_fmt yuv420p -crf 26 docs/videos/tutorial-download-and-try-model.mp4
```

Games: MetaDrive (Apache-2.0) and Flare (GPL / CC-BY-SA art) are free games; their
footage is shown with credit. The clips are development recordings, not ads.
