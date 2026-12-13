"""Widelands (free open-source settlers-style strategy) as a test world: which map theme?

Development only. Widelands is installed from the system package manager
(``apt-get install widelands``; GPL-2.0) and is never redistributed here. Each map
is opened in the Widelands editor (``--editor=<map>``, no AI or scripting needed),
building hints and the grid are switched off, and the camera scrolls to random
places. The label is the map's own ``theme`` from its ``elemental`` file:

    summer, winter, desert, wasteland

Maps are split by name into train and test, so the fresh test only uses maps the
model never saw. Runs offline on a private Xvfb display with its own HOME. Needs
Xvfb, xdotool and ImageMagick ``import``.

    python3 devtools/sim_games/wl_run.py frames --split train --out .dev-data/sims/runs/wl-train
    python3 devtools/sim_games/wl_run.py frames --split test --out .dev-data/sims/runs/wl-test
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import random
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

WIDELANDS = shutil.which("widelands") or "/usr/games/widelands"
MAPS = Path("/usr/share/games/widelands/data/maps")
LABELS = ["summer", "winter", "desert", "wasteland"]
CROP = (0, 0, 1024, 740)  # without the bottom toolbar


def _h(name: str) -> int:
    return int(hashlib.sha256(name.encode()).hexdigest(), 16)


def theme_of(elemental_text: str):
    m = re.search(r'^theme="([a-z]+)"', elemental_text, re.M)
    return m.group(1) if m and m.group(1) in LABELS else None


def maps(split: str) -> list:
    """Per theme, maps in a fixed hash order; every third one is test, so every
    theme is in both splits and no map is in both."""
    by_theme = {}
    for m in sorted(MAPS.glob("*.wmf")):
        e = m / "elemental"
        theme = theme_of(e.read_text(errors="replace")) if e.exists() else None
        if theme:
            by_theme.setdefault(theme, []).append(m)
    out = []
    for theme, ms in by_theme.items():
        for i, m in enumerate(sorted(ms, key=lambda x: _h(x.stem))):
            if ("test" if i % 3 == 0 else "train") == split:
                out.append((theme, m))
    return sorted(out, key=lambda tm: tm[1].stem)


def mostly_water(img_path: Path, limit: float = 0.6) -> bool:
    """True when open water fills the view: water looks the same in every theme."""
    from PIL import Image

    im = Image.open(img_path).convert("RGB").resize((64, 46))
    water = sum(1 for r, g, b in im.getdata() if b > 110 and b > r + 40 and b > g + 10)
    return water > limit * 64 * 46


def run_frames(args) -> dict:
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    home = out / "home"
    (home / ".local/share/widelands").mkdir(parents=True, exist_ok=True)
    (home / ".config/widelands").mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)
    pool = maps(args.split)
    env = dict(
        os.environ, DISPLAY=args.display, SDL_AUDIODRIVER="dummy",
        LIBGL_ALWAYS_SOFTWARE="1", HOME=str(home),
    )  # fmt: skip
    xvfb = subprocess.Popen(
        ["Xvfb", args.display, "-screen", "0", "1024x768x24"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    time.sleep(1.5)
    t0, rows = time.time(), []
    truth = open(out / "truth.jsonl", "w")
    log = open(out / "widelands.log", "w")

    def win():
        w = subprocess.run(
            ["xdotool", "search", "--class", "widelands"], env=env,
            capture_output=True, text=True, timeout=10,
        ).stdout.split()  # fmt: skip
        return w[-1] if w else None

    try:
        for ep, (theme, m) in enumerate(pool):
            proc = subprocess.Popen(
                [WIDELANDS, f"--editor={m}", "--xres=1024", "--yres=768"],
                env=env, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
            )  # fmt: skip
            time.sleep(args.warmup)
            w = win()
            if w is None or proc.poll() is not None:
                print(f"skip {m.stem}: editor did not open", flush=True)
                continue
            subprocess.run(
                ["xdotool", "key", "--window", w, "space"], env=env, timeout=10
            )
            time.sleep(1)
            subprocess.run(["xdotool", "key", "--window", w, "g"], env=env, timeout=10)
            time.sleep(1)
            for _ in range(args.shots):
                keys = [
                    rng.choice(["Left", "Right", "Up", "Down"])
                    for _ in range(rng.randint(3, 12))
                ]
                subprocess.run(
                    ["xdotool", "key", "--window", w, "--delay", "90", *keys],
                    env=env,
                    timeout=30,
                )
                time.sleep(1.2)
                p = out / f"frame_{len(rows):05d}.jpg"
                subprocess.run(
                    ["import", "-window", "root", "-crop",
                     f"{CROP[2] - CROP[0]}x{CROP[3] - CROP[1]}+{CROP[0]}+{CROP[1]}",
                     "-quality", "90", str(p)],
                    env=env, check=True, timeout=20,
                )  # fmt: skip
                if mostly_water(p):
                    p.unlink(missing_ok=True)
                    continue
                row = {"frame": p.name, "episode": ep, "scene": theme, "map": m.stem}
                rows.append(row)
                truth.write(json.dumps(row) + "\n")
                truth.flush()
            os.killpg(proc.pid, signal.SIGTERM)
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid, signal.SIGKILL)
    finally:
        truth.close()
        xvfb.terminate()
    summary = {
        "simulator": "widelands",
        "split": args.split,
        "frames": len(rows),
        "maps": sorted({r["map"] for r in rows}),
        "scenes": {c: sum(r["scene"] == c for r in rows) for c in LABELS},
        "seconds": round(time.time() - t0, 1),
        "out": str(out),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    return summary


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("frames")
    f.add_argument("--split", choices=["train", "test"], default="train")
    f.add_argument("--shots", type=int, default=24, help="pictures per map")
    f.add_argument("--warmup", type=float, default=35.0)
    f.add_argument("--seed", type=int, default=0)
    f.add_argument("--display", default=":92")
    f.add_argument("--out", required=True)
    a = p.parse_args(argv)
    print(json.dumps(run_frames(a)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
