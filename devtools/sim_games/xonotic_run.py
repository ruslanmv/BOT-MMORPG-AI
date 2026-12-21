"""Xonotic recorder for the model factory (dev only; game: GPL, official 0.8.6 release in $XON).

Runs the real Xonotic client (software OpenGL under Xvfb) on a local listen server with built-in bots; we
spectate and switch to the next player every few seconds. One arena (map) per session; the label is the
map the game loaded:

  arena: stormkeep | solarium | glowplant | afterslime | catharsis

Train and fresh-test are separate sessions with different bot skill and bot count (new fights).
Gotchas (devtools/xonotic/screenshot.sh): cl_allow_uid2name 0 skips the stats popup, "togglemenu 0"
closes the welcome dialog, "cmd spectate" + attack follows a player.

  XON=/home/user/Xonotic python3 devtools/sim_games/xonotic_run.py frames --rounds 2 --seconds 90 --display :91 --out RUN
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ARENAS = ["stormkeep", "solarium", "glowplant", "afterslime", "catharsis"]


def grab(display: str, path: Path) -> bool:
    raw = path.with_suffix(".full.png")
    r = subprocess.run(
        ["import", "-display", display, "-window", "root", str(raw)],
        capture_output=True,
    )
    if r.returncode or not raw.exists():
        return False
    from PIL import Image

    im = Image.open(raw).convert("RGB")
    raw.unlink()
    bbox = im.getbbox()
    (im.crop(bbox) if bbox else im).resize((320, 180)).save(path)
    return True


def session(a, arena: str, idx: int, out: Path, tf, counts: dict, n: int) -> int:
    home = Path(tempfile.mkdtemp(prefix="xon-"))
    xon = Path(os.environ.get("XON", "/home/user/Xonotic"))
    cmd = [str(xon / "xonotic-linux64-glx"), "-userdir", str(home), "+set", "vid_fullscreen", "0",
           "+set", "vid_width", "960", "+set", "vid_height", "540", "+set", "cl_allow_uid2name", "0",
           "+set", "cl_allow_uidtracking", "0", "+set", "bot_join_empty", "1", "+set", "bot_number", str(a.bots),
           "+set", "skill", str(a.skill), "+set", "g_warmup", "0", "+set", "crosshair", "0", "+set", "snd_initialized", "0",
           "+exec", "botcam.cfg", "+map", arena]  # fmt: skip
    (home / "data").mkdir(parents=True)
    # menu closes several times (the welcome dialog can open late on slow software GL); then spectate and
    # switch to the next player every 7 s
    (home / "data" / "botcam.cfg").write_text(
        'alias nextcam "+attack; defer 0.3 -attack; defer 7 nextcam"\n'
        'defer 8 "togglemenu 0"\ndefer 11 "togglemenu 0"\ndefer 14 "togglemenu 0"\n'
        'defer 15 "cmd spectate"\ndefer 17 "nextcam"\n'
    )
    env = dict(os.environ, DISPLAY=a.display, LIBGL_ALWAYS_SOFTWARE="1")
    p = subprocess.Popen(
        cmd, cwd=xon, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env
    )
    try:
        time.sleep(a.warmup)
        t_end = time.monotonic() + a.seconds
        while time.monotonic() < t_end and p.poll() is None:
            t0 = time.monotonic()
            name = f"frame_{n:05d}.png"
            if grab(a.display, out / name):
                row = {"frame": name, "episode": f"{arena}-s{a.seed + idx}", "session": a.seed + idx,
                       "scene": arena, "skill": a.skill, "bots": a.bots}  # fmt: skip
                tf.write(json.dumps(row) + "\n")
                tf.flush()
                counts[arena] = counts.get(arena, 0) + 1
                n += 1
            time.sleep(max(0.0, a.every - (time.monotonic() - t0)))
    finally:
        p.kill()
        p.wait()
        shutil.rmtree(home, ignore_errors=True)
    return n


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("mode", choices=["frames"])
    p.add_argument("--rounds", type=int, default=2, help="sessions per arena")
    p.add_argument("--seconds", type=int, default=90)
    p.add_argument("--warmup", type=float, default=20)
    p.add_argument("--every", type=float, default=0.5)
    p.add_argument("--skill", type=int, default=6)
    p.add_argument("--bots", type=int, default=4)
    p.add_argument(
        "--seed", type=int, default=1, help="session id base (bookkeeping only)"
    )
    p.add_argument("--display", default=":91")
    p.add_argument("--arenas", nargs="*", default=ARENAS)
    p.add_argument("--out", default=".dev-data/sims/runs/xonotic")
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t0, n, counts, idx = time.monotonic(), 0, {}, 0
    with open(out / "truth.jsonl", "w") as tf:
        for _ in range(a.rounds):
            for arena in a.arenas:
                n = session(a, arena, idx, out, tf, counts, n)
                idx += 1
    s = {"simulator": "xonotic", "frames": n, "sessions": idx, "skill": a.skill, "bots": a.bots,
         "scenes": counts, "seconds": round(time.monotonic() - t0, 1), "out": str(out)}  # fmt: skip
    (out / "summary.json").write_text(json.dumps(s, indent=2))
    print(json.dumps(s))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
