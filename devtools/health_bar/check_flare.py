"""Does the potion switch read a real game's health bar? Flare, about two minutes (dev only).

    .venv/bin/python devtools/health_bar/check_flare.py [--show DIR]

The test sets the hero's health in a throwaway copy of the save file (Flare's own ``save_hpmp`` setting), so the truth is
known. The bar is shown to the app once, at full health, the way a player does it.
Rule, written before the first reading (2026-12-27): each of nine readings (100 % down to 20 %) at most 5 points off.
The first run failed (13 points: the golden frame counted as health). The blue bar joined after that fix, same rule.
"""

import argparse
import json
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "src"),
    str(ROOT / "devtools" / "flare_quest"),
    str(ROOT / "devtools" / "sim_games"),
]
import flare_run  # noqa: E402
import numpy as np  # noqa: E402
from game import QuestFlare  # noqa: E402
from PIL import Image  # noqa: E402

from bot_mmorpg.plugins.gameplay.health_bar import learn, level  # noqa: E402

BOX = (
    7 / 640,
    2 / 480,
    112 / 640,
    17 / 480,
)  # drawn by eye around the red bar, frame included
BLUE = (
    7 / 640,
    19 / 480,
    112 / 640,
    35 / 480,
)  # the second bar, never looked at while designing
SAVE = "data/flare/saves/empyrean/1/avatar.txt"


def picture(hp: int, mp: int, home: Path, show):
    """Start with this much health; a picture, and the health the game itself saved."""
    fl = QuestFlare(":77", home)
    try:
        _start(fl, hp, mp)
        # the game saves when the world opens: the picture must be from that moment. (The usual "is it loaded?" waits
        # for enough red on the screen, and the hero heals meanwhile: 20 % had become 28 %.)
        f, start = home / SAVE, (home / SAVE).stat().st_mtime_ns
        fl.click(flare_run.PLAY_GAME)
        fl.click(flare_run.LOAD_GAME, wait=0)
        for _ in range(200):
            if f.stat().st_mtime_ns != start:
                break
            time.sleep(0.1)
        time.sleep(0.6)
        shot = home / "shot.png"
        fl.shot(shot)
        img = np.asarray(Image.open(shot).convert("RGB"))
        if show:
            Image.fromarray(img).save(Path(show) / f"hp{hp}.png")
        saved = [x for x in (home / SAVE).read_text().splitlines() if x.startswith("hpmp=")]  # fmt: skip
        return img, [float(v) for v in saved[0].split("=")[1].split(",")]
    finally:
        fl.stop()
        time.sleep(0.5)


def _start(fl, hp: int, mp: int) -> None:
    """QuestFlare.start, with our small add-on in the profile before the game reads it."""
    import shutil

    copy = shutil.copytree

    def with_mod(src, dst, *a, **k):
        r = copy(src, dst, *a, **k)
        if Path(dst).name == "flare":  # the settings folder
            mods = Path(dst) / "mods.txt"
            system = Path("/usr/share/games/flare/mods/mods.txt").read_text()
            mods.write_text(system.rstrip("\n") + "\nhpcheck\n")
        if Path(dst).name == "saves":
            m = Path(dst).parent / "mods" / "hpcheck"
            (m / "engine").mkdir(parents=True)
            (m / "settings.txt").write_text(
                "description=test\ngame=flare-game\nversion=1.0\n"
            )
            (m / "engine" / "misc.txt").write_text("APPEND\nsave_hpmp=1\n")
            f = Path(dst) / "empyrean" / "1" / "avatar.txt"
            f.write_text(f.read_text().rstrip("\n") + f"\nhpmp={hp},{mp}\n")
        return r

    shutil.copytree = with_mod
    try:
        fl.start()
    finally:
        shutil.copytree = copy


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--show")
    a = p.parse_args()
    if a.show:
        Path(a.show).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        img, most = picture(9999, 9999, Path(t) / "h", a.show)
        bars, rows = [learn(img, BOX), learn(img, BLUE)], []
        for n in range(
            10, 1, -1
        ):  # the blue bar goes the other way round, so the two cannot be mixed up
            share = (n / 10, (12 - n) / 10)
            img, now = picture(*(round(m * s) for m, s in zip(most, share)), Path(t) / "h", a.show)  # fmt: skip
            got = [level(img, b) for b in bars]
            rows.append([(round(100 * v / m), None if g is None else round(100 * g)) for v, m, g in zip(now, most, got)])  # fmt: skip
            print(rows[-1], flush=True)
    worst = [max(999 if g is None else abs(g - w) for w, g in (r[k] for r in rows)) for k in (0, 1)]  # fmt: skip
    print(json.dumps({"red [true %, read %]": [r[0] for r in rows], "blue": [r[1] for r in rows], "worst": worst, "pass": max(worst) <= 5}))  # fmt: skip


if __name__ == "__main__":
    main()
