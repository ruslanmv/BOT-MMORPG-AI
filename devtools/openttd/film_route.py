"""Film the OpenTTD bus-route AI (BotRoute) on a final-test map with real graphics (evidence video, docs/g09-openttd-route.md).

OpenTTD is deterministic: the same seed + the same frozen script give the same towns, road, stops and cash as the logged
final. The camera is placed by the game's own start script (zoomto + scrollto), the mouse is parked at the screen edge,
the game window is recorded with ffmpeg (x11grab, cursor hidden) and sped up.

    python3 devtools/openttd/film_route.py --seed 2000 --tile 46269 --seconds 305 --speed 5 --out evidence.mp4

--tile: the map tile to centre on (y * 256 + x on the 256x256 maps). For seed 2000 the stops are 40136 and 52403 (from the
logged BOTSTAT line 'result built ... stopA=... stopB=...'), so 46269 shows the whole route. Needs Xvfb, xdotool, ffmpeg and
OpenTTD 13 with OpenGFX (apt).
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "sim_games"))
import ottd_route  # noqa: E402  (same CONFIG, AI folder and binary as the logged runs)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--tile", type=int, required=True)
    ap.add_argument("--zoom", type=int, default=3)
    ap.add_argument("--seconds", type=int, default=305, help="real seconds to record")
    ap.add_argument(
        "--speed", type=float, default=5.0, help="speed-up of the final video"
    )
    ap.add_argument("--display", default=":93")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix="ottd-film-") as tmp:
        home = Path(tmp) / "home"
        share = home / ".local" / "share" / "openttd"
        shutil.copytree(ottd_route.AI_DIR, share / "ai" / "BotRoute")
        (share / "scripts").mkdir(parents=True)
        (share / "scripts" / "game_start.scr").write_text(
            f"start_ai BotRoute mode={ottd_route.MODES['planner']},max_buses=5\nzoomto {a.zoom}\nscrollto instant {a.tile}\n"
        )
        cfg = Path(tmp) / "cfg.cfg"
        cfg.write_text(
            ottd_route.CONFIG + "[misc]\nresolution = 1280,720\nfullscreen = false\n"
        )
        xvfb = subprocess.Popen(
            ["Xvfb", a.display, "-screen", "0", "1280x720x24"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        time.sleep(1)
        env = {
            "HOME": str(home),
            "DISPLAY": a.display,
            "PATH": "/usr/bin:/bin:/usr/games",
        }
        log = open(Path(tmp) / "run.log", "w")
        game = subprocess.Popen([ottd_route.OPENTTD, "-v", "sdl", "-s", "null", "-m", "null", "-c", str(cfg), "-g", "-G", str(a.seed),
                                 "-d", "script=4"], env=env, stdout=log, stderr=log)  # fmt: skip
        raw = Path(tmp) / "raw.mp4"
        try:
            time.sleep(5)
            subprocess.run(
                ["xdotool", "mousemove", "1279", "360"], env=env, check=False
            )  # park the game's own cursor
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-draw_mouse", "0", "-framerate", "30",
                            "-video_size", "1280x720", "-i", a.display, "-t", str(a.seconds), "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "23", "-pix_fmt", "yuv420p", str(raw)], env=env, check=True)  # fmt: skip
        finally:
            game.terminate()
            xvfb.terminate()
            log.close()
        built = [
            ln
            for ln in (Path(tmp) / "run.log").read_text(errors="replace").splitlines()
            if "result built" in ln
        ]
        print(
            built[-1]
            if built
            else "no 'result built' line (check that the route matches the logged final)"
        )
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-ss", "2", "-i", str(raw), "-vf", f"setpts=PTS/{a.speed},fps=30", "-an",
                        "-c:v", "libx264", "-crf", "22", "-pix_fmt", "yuv420p", "-movflags", "+faststart", a.out], check=True)  # fmt: skip
    print(a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
