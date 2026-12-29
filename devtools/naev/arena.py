"""Naev duels: our pilot against the game's own pilot in the same ship (free game, GPL-3, offline, own display).

    python devtools/naev/arena.py --a duelist --b pirate --seeds 1-10 [--shot out.png] [--trace]

It makes a private copy of the game's data folder (links, a few KB), puts our start event and our pilot script in it and
starts a new game there. Every duel comes from its seed: distance, angle and the directions both ships face.
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path("/usr/share/naev/dat")
FAKETIME = "/usr/lib/x86_64-linux-gnu/faketime/libfaketime.so.1"
SHIP = "Lancelot"
CORES = [
    ("Unicorp PT-200 Core System", 1),
    ("Unicorp Hawk 300 Engine", 1),
    ("Unicorp D-4 Light Plating", 1),
]
LOADS = {  # the same for both ships, always
    "laser": [("Laser Cannon MK1", 4)],
    "laser3": [("Laser Cannon MK3", 4)],
    "gauss": [("Gauss Gun", 4)],
    "vulcan": [("Vulcan Gun", 4)],
    "ripper": [("Ripper Cannon", 1), ("Gauss Gun", 3)],
    "shredder": [("Shredder", 2), ("Gauss Gun", 2)],
}


def duel(seed: int, a: str, b: str, na: int = 1, nb: int = 1) -> dict:
    r = random.Random(seed)
    return {"seed": seed, "a": a, "b": b, "na": na, "nb": nb, "dist": r.randint(1200, 2600), "angle": r.randint(0, 359),
            "dir_a": r.randint(0, 359), "dir_b": r.randint(0, 359)}  # fmt: skip


def lua(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return json.dumps(v)
    if isinstance(v, dict):
        return "{" + ", ".join(f"{k} = {lua(x)}" for k, x in v.items()) + "}"
    if isinstance(v, (list, tuple)):
        return "{" + ", ".join(lua(x) for x in v) + "}"
    return repr(v)


def data_copy(root: Path, cfg: dict) -> Path:
    dat = root / "dat"
    subprocess.run(["cp", "-rs", str(DATA), str(dat)], check=True)
    start = dat / "events" / "start.lua"
    start.unlink()
    shutil.copy(HERE / "duel_start.lua", start)
    for f in HERE.glob("pilot_*.lua"):
        shutil.copy(f, dat / "ai" / f.name.replace("pilot_", ""))
    text = "return " + lua(cfg) + "\n"
    for place in (dat, dat / "scripts"):
        (place / "duel_config.lua").write_text(text)
    return dat


def key(display: str, *keys: str) -> None:
    subprocess.run(["xdotool", "key", "--delay", "60", *keys], env={**os.environ, "DISPLAY": display}, check=False)  # fmt: skip


def run(duels: list, display: str = ":97", limit: float = 120, wall: float = 600, shot: str = "", trace=False, load="laser", params=None, net=None, weights=None,
        size=(640, 360), fps: int = 60, speed: float = 1, log: str = "") -> list:  # fmt: skip
    root = Path(tempfile.mkdtemp(prefix="naev-"))
    cfg = {
        "ship": SHIP,
        "outfits": CORES + LOADS[load],
        "params": params or {},
        "net": net or False,
        "weights": weights or [],
        "duels": duels,
        "limit": limit,
        "tick": 500,
        "trace": trace,
    }
    x = game = None
    out = Path(log) if log else root / "log.txt"
    try:
        dat = data_copy(root, cfg)
        x = subprocess.Popen(["Xvfb", display, "-screen", "0", f"{size[0]}x{size[1]}x24"], stderr=subprocess.DEVNULL)  # fmt: skip
        time.sleep(1)
        env = {**os.environ, "DISPLAY": display, "HOME": str(root), "XDG_RUNTIME_DIR": str(root), "LP_NUM_THREADS": "1"}  # fmt: skip
        if (
            speed != 1
        ):  # a faster clock for the game only; it still computes the same small steps
            env |= {
                "LD_PRELOAD": FAKETIME,
                "FAKETIME": f"+0 x{speed}",
                "FAKETIME_NO_CACHE": "0",
            }
        with out.open("w") as f:
            game = subprocess.Popen(["stdbuf", "-oL", "/usr/games/naev", "-M", "-F", str(fps), "-W", str(size[0]), "-H", str(size[1]), str(dat)],
                                    stdout=f, stderr=subprocess.STDOUT, env=env)  # fmt: skip
        t0 = time.time()
        while "Reached main menu" not in out.read_text(errors="replace"):
            if time.time() - t0 > 40 or game.poll() is not None:
                raise RuntimeError("the game did not reach its menu: " + out.read_text(errors="replace")[-600:])  # fmt: skip
            time.sleep(0.3)
        time.sleep(1)
        key(display, "Return")
        time.sleep(0.6)
        key(display, "n")
        time.sleep(0.6)
        key(display, "b", "o", "t", "Return")
        time.sleep(0.8)
        key(display, "Return")  # "Normal speed"
        for _ in range(3):  # the intro story
            time.sleep(1)
            if "DUEL START" not in out.read_text(errors="replace"):
                key(display, "Escape")
        shot_done = not shot
        while time.time() - t0 < wall and game.poll() is None:
            text = out.read_text(errors="replace")
            if not shot_done and time.time() - t0 > 20:
                subprocess.run(
                    ["import", "-window", "root", shot], env=env, check=False
                )
                shot_done = True
            if (
                ("DUELS DONE" in text and shot_done)
                or "stack traceback" in text
                or re.search(r"Lua.*rror", text)
            ):
                break
            time.sleep(0.3)
        text = out.read_text(errors="replace")
    finally:
        for p in (game, x):
            if p and p.poll() is None:
                p.kill()
                p.wait()
        shutil.rmtree(root, ignore_errors=True)
    rows = []
    for m in re.finditer(
        r"DUEL END (\d+) t=([\d.]+) a=(\d+)/([\d.]+) b=(\d+)/([\d.]+)", text
    ):
        d = duels[int(m[1]) - 1]
        ka, kb = int(m[3]), int(m[5])
        rows.append({**d, "t": float(m[2]), "a_left": ka, "a_hp": float(m[4]), "b_left": kb, "b_hp": float(m[6]),
                     "a_won": kb == 0 and ka > 0, "b_won": ka == 0 and kb > 0})  # fmt: skip
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--a", default="duelist")
    ap.add_argument("--b", default="pirate")
    ap.add_argument("--seeds", default="1-4")
    ap.add_argument("--display", default=":97")
    ap.add_argument("--wall", type=float, default=600)
    ap.add_argument("--limit", type=float, default=120)
    ap.add_argument("--shot", default="")
    ap.add_argument("--log", default="")
    ap.add_argument("--fps", type=int, default=60)
    ap.add_argument("--speed", type=float, default=1)
    ap.add_argument("--load", default="laser", choices=sorted(LOADS))
    ap.add_argument("--params", default="{}")
    ap.add_argument("--na", type=int, default=1)
    ap.add_argument("--nb", type=int, default=1)
    ap.add_argument("--net", default="", help="a JSON file with the learned numbers")
    ap.add_argument("--trace", action="store_true")
    a = ap.parse_args()
    lo, _, hi = a.seeds.partition("-")
    rows = run([duel(s, a.a, a.b, a.na, a.nb) for s in range(int(lo), int(hi or lo) + 1)], a.display, a.limit, a.wall, a.shot, a.trace, fps=a.fps, speed=a.speed, load=a.load, params=json.loads(a.params), net=json.loads(Path(a.net).read_text())["w"] if a.net else None, log=a.log)  # fmt: skip
    for r in rows:
        print(json.dumps(r))
    print(json.dumps({"n": len(rows), "a_won": sum(r["a_won"] for r in rows), "b_won": sum(r["b_won"] for r in rows)}))  # fmt: skip


if __name__ == "__main__":
    main()
