"""OpenArena recorder for the model factory (dev only; game: GPL-2.0 engine, free assets, from apt).

Runs the real game (ioquake3 engine, software OpenGL under Xvfb) with bots only: our client joins as a
spectator and follows a bot. One arena (map) per session; the label is the arena we loaded:

  arena: oa_dm1 | oa_dm4 | oa_dm7 | islanddm | am_lavaarena

Train and fresh-test are separate sessions with different bot skill and bot count, so the test pictures
come from new fights never seen in training.

  python3 devtools/sim_games/openarena_run.py frames --rounds 2 --seconds 90 --skill 3 --bots 5 --display :91 --out RUN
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

ARENAS = ["oa_dm1", "oa_dm4", "oa_dm7", "islanddm", "am_lavaarena"]
CFG = """set bot_minplayers {bots}
set g_spSkill {skill}
set fraglimit 0
set timelimit 0
set g_doWarmup 0
set followloop "follownext; wait 600; vstr followloop"
"""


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
    bbox = im.getbbox()  # the 960x540 game window inside the black root
    (im.crop(bbox) if bbox else im).resize((320, 180)).save(path)
    return True


def session(a, arena: str, idx: int, out: Path, tf, counts: dict, n: int) -> int:
    home = Path(tempfile.mkdtemp(prefix="oa-"))
    (home / "baseoa").mkdir()
    (home / "baseoa" / "botcam.cfg").write_text(CFG.format(bots=a.bots, skill=a.skill))
    cmd = ["/usr/games/openarena", "+set", "fs_homepath", str(home), "+set", "r_fullscreen", "0",
           "+set", "r_mode", "-1", "+set", "r_customwidth", "960", "+set", "r_customheight", "540",
           "+set", "s_initsound", "0", "+set", "com_introplayed", "1", "+exec", "botcam.cfg",
           "+map", arena, "+wait", "300", "+team", "spectator", "+wait", "200", "+vstr", "followloop"]  # fmt: skip
    p = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=dict(os.environ, DISPLAY=a.display),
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
    p.add_argument("--warmup", type=float, default=22)
    p.add_argument("--every", type=float, default=0.5)
    p.add_argument("--skill", type=int, default=3)
    p.add_argument("--bots", type=int, default=5)
    p.add_argument(
        "--seed", type=int, default=1, help="session id base (bookkeeping only)"
    )
    p.add_argument("--display", default=":91")
    p.add_argument("--out", default=".dev-data/sims/runs/openarena")
    a = p.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t0, n, counts, idx = time.monotonic(), 0, {}, 0
    with open(out / "truth.jsonl", "w") as tf:
        for _ in range(a.rounds):
            for arena in ARENAS:
                n = session(a, arena, idx, out, tf, counts, n)
                idx += 1
    s = {"simulator": "openarena", "frames": n, "sessions": idx, "skill": a.skill, "bots": a.bots,
         "scenes": counts, "seconds": round(time.monotonic() - t0, 1), "out": str(out)}  # fmt: skip
    (out / "summary.json").write_text(json.dumps(s, indent=2))
    print(json.dumps(s))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
