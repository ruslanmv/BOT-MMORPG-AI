"""Xonotic clean presentation capture for the tutorial (dev only; game GPL, official 0.8.6 client in $XON).

Stage 1: start a NEW bot match on a local listen server (spectator camera, switches player every 9 s),
let it settle, then grab the Xvfb screen with ffmpeg x11grab at 1280x720. llvmpipe renders only about 12
distinct frames per second while following bots, so the game runs in slow motion (slowmo 0.3) and the
screen is grabbed at 9 fps: each frame is 1/30 s of game time and 30 fps playback is real game speed. Stage 2: run the approved model on every frame
and write presentation-capture.v1 + presentation-events.v1 (devtools/showcase/presentation.py).
Truth for every frame is the arena the game loaded (the model's label rule).

  XON=/home/user/Xonotic .venv/bin/python devtools/showcase/xon_clean_capture.py --map solarium --display :93 OUT_DIR
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "src")]

CFG = """alias nextcam "+attack; defer 0.3 -attack; defer 9 nextcam"
defer 8 "togglemenu 0"
defer 11 "togglemenu 0"
defer 14 "togglemenu 0"
defer 15 "cmd spectate"
defer 17 "nextcam"
"""


def record(a, raw: Path) -> None:
    xon = Path(os.environ.get("XON", "/home/user/Xonotic"))
    home = Path(tempfile.mkdtemp(prefix="xonclean-"))
    (home / "data").mkdir(parents=True)
    (home / "data" / "botcam.cfg").write_text(CFG)
    cmd = [str(xon / "xonotic-linux64-glx"), "-userdir", str(home), "+set", "vid_fullscreen", "0",
           "+set", "vid_width", "1280", "+set", "vid_height", "720", "+set", "cl_allow_uid2name", "0",
           "+set", "cl_allow_uidtracking", "0", "+set", "bot_join_empty", "1", "+set", "bot_number", str(a.bots),
           "+set", "skill", str(a.skill), "+set", "g_warmup", "0", "+set", "crosshair", "0",
           "+set", "snd_initialized", "0", "+set", "cl_maxfps", "30", "+exec", "botcam.cfg", "+map", a.map,
           "+set", "slowmo", str(a.slowmo)]  # fmt: skip
    env = dict(os.environ, DISPLAY=a.display, LIBGL_ALWAYS_SOFTWARE="1")
    p = subprocess.Popen(
        cmd, cwd=xon, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env
    )
    try:
        time.sleep(a.warmup)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "x11grab", "-framerate", f"{30 * a.slowmo:g}", "-video_size", "1280x720",
                        "-i", a.display, "-frames:v", str(a.frames), "-c:v", "libx264", "-crf", "10",
                        "-preset", "ultrafast", str(raw)], check=True)  # fmt: skip
    finally:
        p.kill()
        p.wait()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("--map", default="solarium")
    ap.add_argument("--display", default=":93")
    ap.add_argument("--frames", type=int, default=1800)
    ap.add_argument("--warmup", type=float, default=25)
    ap.add_argument("--bots", type=int, default=4)
    ap.add_argument("--skill", type=int, default=7)
    ap.add_argument(
        "--slowmo",
        type=float,
        default=0.3,
        help="game speed; the screen is grabbed at 30*slowmo fps",
    )
    ap.add_argument("--repo", default="ruslanmv/autoteach-xonotic-arena")
    ap.add_argument("--bundle")
    a = ap.parse_args()
    import presentation as pr
    from showcase import frames_of

    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    raw = out / "raw.mp4"
    t0 = time.time()
    record(a, raw)
    model, man, entry = pr.approved_model(a.repo, a.bundle)
    meta = {
        "game": "Xonotic", "game_version": "0.8.6", "simulator": "Xonotic (real game client, llvmpipe)",
        "simulator_version": "0.8.6", "level": a.map, "track": None, "seed": None,
        "difficulty": f"built-in bots, skill {a.skill}, {a.bots} bots",
        "driver": "Xonotic's own built-in bots play; our client spectates and switches player every 9 s",
        "controller": "no BOT-MMORPG-AI input to the game; the model only observes and classifies each frame",
        "step_size_s": round(1 / 30, 6),
        "timing": f"the game ran in slow motion (slowmo {a.slowmo}) and the window was grabbed with ffmpeg x11grab at "
                  f"{30 * a.slowmo:g} fps of wall time, so each kept frame is 1/30 s of game time and 30 fps playback is "
                  "real game speed; software OpenGL (llvmpipe) cannot render 30 distinct fps at 1280x720 in real time; "
                  "no interpolated or invented frames",
        "sim_speed": a.slowmo, "capture_fps_wall": 30 * a.slowmo, "measured_game_seconds": round(a.frames / 30, 1),
        "truth_rule": "the arena (map) the game loaded, the same label rule as training (devtools/sim_games/xonotic_run.py)",
        "recorded_at": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime(t0)),
    }  # fmt: skip
    prov = pr.write_capture(
        frames_of(raw), out, a.repo, entry, model, man, lambda k: a.map, meta, a.frames
    )
    raw.unlink()
    print(
        json.dumps(
            {
                k: prov.get(k)
                for k in (
                    "frames",
                    "scored_frames",
                    "right",
                    "distinct_frames_mpdecimate",
                    "video_sha256",
                )
            }
        )
    )


if __name__ == "__main__":
    main()
