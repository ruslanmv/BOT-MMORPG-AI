"""Film our TORCS driver with the game's own movie mode: every picture is drawn, exactly 30 per second (dev only).

    python devtools/torcs/film.py --net NET.txt --track forza --out film.mp4 --seconds 60 --camera F2

The pictures go straight into the video and are deleted on the way, so the disk never fills up. ``--trace`` keeps the
driver's own notes (speed, line, gear per 0.1 s) for captions.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import torcs as T


def edit(path: Path, changes: dict) -> None:
    import re

    s = path.read_text(encoding="latin1")
    for name, val in changes.items():
        s, n = re.subn(rf'(name="{name}"[^>]*val=")[^"]*"', rf"\g<1>{val}\"".replace('\\"', '"'), s)  # fmt: skip
        if not n:
            print("no setting called", name, "in", path.name, file=sys.stderr)
    path.write_text(s, encoding="latin1")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--net", required=True)
    ap.add_argument("--track", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--seconds", type=float, default=60, help="race time to film")
    ap.add_argument("--camera", nargs="*", default=["F3"], help="camera keys pressed before filming (F2 inside, F3 behind, F6..F11 track side)")  # fmt: skip
    ap.add_argument("--laps", type=int, default=3)
    ap.add_argument("--size", default="1280x720")
    ap.add_argument("--display", default=":97")
    ap.add_argument("--trace")
    ap.add_argument("--rivals", nargs="*", default=[])
    ap.add_argument("--limit", type=float, default=900, help="give up after this many real seconds")  # fmt: skip
    ap.add_argument(
        "--debug", action="store_true", help="keep screenshots of the menus"
    )
    a = ap.parse_args()
    w, h = a.size.split("x")
    root = Path(tempfile.mkdtemp(prefix="torcs-film-"))
    shots = root / "shots"
    shots.mkdir()
    b = T.Bench(root / "g")
    cfg = b.home / "config"
    edit(cfg / "raceengine.xml", {"enable capture": "yes", "fps": "30", "output directory": str(shots)})  # fmt: skip
    edit(cfg / "screen.xml", {"x": w, "y": h, "fullscreen": "no"})  # fmt: skip
    drivers = [("botmmo", 0)] + [(r, T.STOCK[r]) for r in a.rivals]
    shutil.copy(b.race_file(a.track, drivers, a.laps), cfg / "raceman" / "quickrace.xml")  # fmt: skip
    x = subprocess.Popen(["Xvfb", a.display, "-screen", "0", f"{w}x{h}x24"], stderr=subprocess.DEVNULL)  # fmt: skip
    env = b.env | {"DISPLAY": a.display, "BOTMMO_NET": str(Path(a.net).resolve()), "BOTMMO_LAPS": str(a.laps)}  # fmt: skip
    if a.trace:
        env["BOTMMO_TRACE"] = str(Path(a.trace).resolve())
    time.sleep(1)
    log = open(root / "game.log", "w")
    g = subprocess.Popen([str(b.lib / "torcs-bin"), "-l", str(b.home), "-L", str(b.lib), "-D", str(b.data)],
                         cwd=b.data, env=env, stdout=log, stderr=log)  # fmt: skip
    ff = None
    n = 0

    def key(*k):
        subprocess.run(["xdotool", "key", *k], env={**os.environ, "DISPLAY": a.display}, check=True)  # fmt: skip

    def shot(name):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "x11grab", "-video_size", a.size, "-i", a.display, "-frames:v", "1", str(root / name)])  # fmt: skip

    try:
        time.sleep(4)
        subprocess.run(["xdotool", "mousemove", "2", "2"], env={**os.environ, "DISPLAY": a.display})  # fmt: skip
        for k in ["Return"] * 4:  # close the intro, Race, Quick Race, New Race
            key(k)
            time.sleep(1.5)
            if a.debug:
                shot(f"menu{len(list(root.glob('menu*')))}.png")
        for _ in range(
            60
        ):  # the race is loaded when the driver starts its notes / the log says so
            time.sleep(0.5)
            if "RE_STATE_RACE\n" in (root / "game.log").read_text(errors="ignore"):
                break
        key("c")
        for k in a.camera:
            key(k)
        ff = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-y", "-f", "image2pipe", "-framerate", "30", "-c:v", "png", "-i", "-",
                               "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", "-pix_fmt", "yuv420p", "-movflags", "+faststart", a.out],
                              stdin=subprocess.PIPE)  # fmt: skip
        t0 = time.time()
        while n < a.seconds * 30 and time.time() - t0 < a.limit and g.poll() is None:
            for f in sorted(shots.glob("*.png"))[
                :-1
            ]:  # the newest may still be half written
                ff.stdin.write(f.read_bytes())
                f.unlink()
                n += 1
            time.sleep(0.2)
        shot("last.png")
    finally:
        for p in (g, x):
            p.terminate()
        if ff:
            try:
                ff.stdin.close()
            except BrokenPipeError:
                pass
            ff.wait()
        shutil.copy(root / "game.log", a.out + ".log")
        for f in root.glob("*.png") if a.debug or not n else []:
            shutil.copy(f, f"{a.out}.{f.name}")
        shutil.rmtree(root, ignore_errors=True)
    print(n, "pictures ->", a.out)
    return 0 if n else 1


if __name__ == "__main__":
    sys.exit(main())
