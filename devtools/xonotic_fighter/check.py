"""One minute: does Xonotic give pictures, obey keys and turns, and label enemies and allies in the right place?
python devtools/xonotic_fighter/check.py --out <folder>      (writes labels.png to look at)"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "windows_pc")]
import fight_env as fe  # noqa: E402
import gentle  # noqa: E402


def hold(m, seconds: float, **keys) -> None:
    """Give the order again and again: the safety timer lets go of the keys after fe.HOLD seconds without one."""
    end = time.time() + seconds
    while time.time() < end:
        m.act(**keys)
        time.sleep(fe.HOLD / 8)
    m.act()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--map", default="stormkeep")
    a = ap.parse_args()
    from PIL import Image, ImageDraw

    gentle.begin("checking Xonotic")
    out = Path(a.out)
    with fe.Match(a.map, out) as m:
        time.sleep(2)
        n, t = m.n, time.time()
        me, others = m.labels()
        ask = time.time() - t
        hold(m, 1.0, yaw=90)
        time.sleep(0.2)
        turned = (me.yaw - m.labels()[0].yaw) % 360
        p = m.labels()[0].eye
        hold(m, 1.0, forward=True)
        walked = math.dist(p[:2], m.labels()[0].eye[:2])
        print(json.dumps({"others": len(others), "allies": sum(o.ally for o in others), "ask_ms": round(ask * 1000),
                          "turned_deg": round(turned), "walked": round(walked)}), flush=True)  # fmt: skip
        good, end = [], time.time() + 35
        while time.time() < end and len(good) < 6:
            m.act(yaw=60, forward=True)
            pic = m.picture()
            me, others = m.labels()
            if any(o.seen and o.box and not o.dead for o in others):
                good.append((pic.copy(), others))
                time.sleep(0.8)
        print(json.dumps({"pictures_a_second": round((m.n - n) / (time.time() - t), 1), "with_fighters": len(good)}), flush=True)  # fmt: skip
    sheet = Image.new("RGB", (fe.W * 6 // 2 * 2, fe.H * 2 * 2 // 2 * 2))
    for i, (pic, others) in enumerate(good):
        im = Image.fromarray(pic).resize((fe.W, fe.H))
        d = ImageDraw.Draw(im)
        for o in others:
            if o.box and o.seen and not o.dead:
                d.rectangle([o.box[0] * fe.W, o.box[1] * fe.H, o.box[2] * fe.W, o.box[3] * fe.H], outline=(0, 255, 0) if o.ally else (255, 0, 0))  # fmt: skip
        sheet.paste(im, ((i % 3) * fe.W, (i // 3) * fe.H))
    sheet.crop((0, 0, fe.W * 3, fe.H * 2)).save(out / "labels.png")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
