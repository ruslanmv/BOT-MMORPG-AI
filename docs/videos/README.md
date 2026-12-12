# 🎬 Tutorial videos

Short clips you can use in tutorials. Everything here was recorded from the real app
and the real published models.

| Video | What you see |
|---|---|
| [tutorial-download-and-try-model.mp4](tutorial-download-and-try-model.mp4) | **ModelHub → Download models → 🧪 Test worlds → Flare → Download → Try it.** The model says "Inventory, very sure". 29 s. |
| [metadrive-demo.mp4](metadrive-demo.mp4) · [GIF](metadrive-demo.gif) | The MetaDrive model on a **new drive it never saw**: "car close" or "road clear" on every frame. ✓ = the game agrees. 105 of 120 right. |
| [flare-demo.mp4](flare-demo.mp4) · [GIF](flare-demo.gif) | The Flare model on a **new play session**: which screen is open. 42 of 42 right. |

<p align="center"><img src="metadrive-demo.gif" width="480" alt="MetaDrive model answering live"> <img src="flare-demo.gif" width="480" alt="Flare model answering live"></p>

The MetaDrive score is honest: on brand-new maps the model is right about 3 times out
of 4, so you will see some red ✗ frames.

## Make them again

```bash
# model clips (exact published models from Hugging Face, fresh recordings)
.venv/bin/python devtools/sim_games/demo_video.py metadrive md-verify \
    ruslanmv/autoteach-metadrive-traffic docs/videos/metadrive-demo --title "MetaDrive · is a car close?" --frames 120 --width 800
.venv/bin/python devtools/sim_games/demo_video.py flare flare-verify \
    ruslanmv/autoteach-flare-screens docs/videos/flare-demo --title "Flare · which screen is open?" --frames 42 --fps 2 --width 800

# app tutorial: start an AutoTeach sidecar, then record with Playwright
node devtools/sim_games/tutorial_video.js http://127.0.0.1:PORT TOKEN "$PWD" docs/results/img/flare-inventory.jpg /tmp/videos
ffmpeg -i /tmp/videos/*.webm -c:v libx264 -pix_fmt yuv420p -crf 26 docs/videos/tutorial-download-and-try-model.mp4
```

Games: MetaDrive (Apache-2.0) and Flare (GPL / CC-BY-SA art) are free games; their
footage is shown with credit. The clips are development recordings, not ads.
