"""SuperTuxKart capture for the showcase worker (runs inside the pystk2 venv, dev only).

pystk2 renders off-screen, so instead of grabbing a window this steps the race exactly
1/30 s of game time per frame and pipes every rendered frame to FFmpeg: 30 fps of real
game time, frame-stepped (not wall clock; written in the manifest). The game's own AI
drives our kart among rival karts; the truth "kart_close / clear" is logged per frame.

    xvfb-run -a .dev-data/sims/venv-stk/bin/python devtools/showcase/stk_capture.py \\
        --track cocoa_temple --seconds 15 --out seg.mkv --truth seg.json
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sim_games"))

FPS, W, H = 30, 1280, 720


def main(argv=None) -> int:
    import numpy as np
    import pystk2

    import stk_run

    p = argparse.ArgumentParser()
    p.add_argument("--track", required=True)
    p.add_argument("--seconds", type=float, default=15)
    p.add_argument("--karts", type=int, default=6)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--skip-s", type=float, default=4.0, help="countdown to leave out")
    p.add_argument("--out", required=True)
    p.add_argument("--truth", required=True)
    a = p.parse_args(argv)

    cfg = pystk2.GraphicsConfig.hd()
    cfg.screen_width, cfg.screen_height = W, H
    pystk2.init(cfg)
    rc = pystk2.RaceConfig(
        track=a.track, num_kart=a.karts, laps=3, seed=a.seed, difficulty=2
    )
    rc.step_size = 1.0 / FPS
    rc.players[0].controller = pystk2.PlayerConfig.Controller.AI_CONTROL
    race = pystk2.Race(rc)
    race.start()
    st = pystk2.WorldState()
    enc = subprocess.Popen(
        ["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "rawvideo",
         "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-c:v", "libx264", "-preset", "ultrafast", "-crf", "10", "-pix_fmt", "yuv444p",
         a.out],
        stdin=subprocess.PIPE,
    )  # fmt: skip
    track = []
    skip = int(a.skip_s * FPS)
    for i in range(skip + int(a.seconds * FPS)):
        race.step()
        if i < skip:
            continue
        st.update()
        k = st.karts[0]
        around = stk_run.karts_around(
            k.location, k.front, [o.location for o in st.karts[1:]]
        )
        track.append((round((i - skip) / FPS, 3), stk_run.kart_scene(around)))
        enc.stdin.write(
            np.ascontiguousarray(race.render_data[0].image, dtype=np.uint8).tobytes()
        )
    enc.stdin.close()
    enc.wait()
    race.stop()
    del race
    Path(a.truth).write_text(json.dumps({"track": a.track, "truth_track": track}))
    return 0 if enc.returncode == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
