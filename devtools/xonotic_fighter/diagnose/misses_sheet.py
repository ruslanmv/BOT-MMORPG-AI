"""Look at the mistakes: labels (white), answers (yellow) on practice pictures where the eyes and the labels disagree.

    python devtools/xonotic_fighter/diagnose/misses_sheet.py <out.png> <clip.npz> ...   # XON_EYES = weights

Also prints, per clip: picture age, share found, and found when the labels are moved in time (a wrong age shows here).
Run it from the repository root with PYTHONPATH="src;.".
"""

import os
import sys
from pathlib import Path

import numpy as np
import torch
from PIL import Image, ImageDraw

from devtools.xonotic_fighter.temporal import learn as l
from devtools.xonotic_fighter.temporal.vision import ArenaVision

torch.set_num_threads(2)
net = ArenaVision().eval()
weights = os.environ.get("XON_EYES", "H:/botmmo/xonotic-models/temporal3/spatial.pt")
net.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))


def answers(c):
    r, mo, out = c["rows"], l.motion(c["rows"]), {}
    for i in range(len(r)):
        if not r[i, 5] or not c["boxes"][i]:
            continue
        x = (
            torch.from_numpy(c["pictures"][i].copy()).permute(2, 0, 1)[None].float()
            / 127.5
            - 1
        )
        with torch.inference_mode():
            o = net(x, torch.from_numpy(mo[i : i + 1]), None, temporal=False)
        out[i] = [
            q
            for q in l.decode(o.local[0], own_team=int(r[i, 4])) or []
            if q.confidence > 0.5
        ]
    return out


def hit(b, d):
    return any(
        b[2] - 0.02 < q.x < b[4] + 0.02 and b[3] - 0.03 < q.y < b[5] + 0.03 for q in d
    )


tiles = []
for name in sys.argv[2:]:
    raw = l.one(Path(name))
    age = float(l.delay_of(raw))
    base = l.align(raw, age)
    got = answers(base)
    line = []
    for shift in (-0.2, -0.1, 0.0, 0.1, 0.2):
        c = l.align(l.one(Path(name)), age + shift)
        pairs = [
            (b, got[i])
            for i in got
            if i < len(c["boxes"])
            for b in c["boxes"][i] or []
            if b[5] - b[3] >= 0.03
        ]
        line.append(
            f"{shift:+.1f}s {np.mean([hit(b, d) for b, d in pairs]) if pairs else 0:.0%} of {len(pairs)}"
        )
    print(
        Path(name).stem,
        "age",
        round(age, 3),
        "| found with labels moved:",
        " | ".join(line),
        flush=True,
    )
    wrong = [
        i
        for i in got
        if any(b[5] - b[3] >= 0.05 and not hit(b, got[i]) for b in base["boxes"][i])
    ]
    for i in wrong[:: max(1, len(wrong) // 4)][:4]:
        im = Image.fromarray(base["pictures"][i]).resize((640, 360))
        d = ImageDraw.Draw(im)
        for b in base["boxes"][i]:
            d.rectangle(
                (b[2] * 640, b[3] * 360, b[4] * 640, b[5] * 360),
                outline="white",
                width=2,
            )
        for q in got[i]:
            d.ellipse(
                (q.x * 640 - 6, q.y * 360 - 6, q.x * 640 + 6, q.y * 360 + 6),
                outline="yellow",
                width=3,
            )
        d.text((6, 6), f"{Path(name).stem} {i}", fill="white")
        tiles.append(im)
sheet = Image.new("RGB", (640 * 4, 360 * max(1, (len(tiles) + 3) // 4)))
for k, im in enumerate(tiles):
    sheet.paste(im, (k % 4 * 640, k // 4 * 360))
sheet.save(sys.argv[1])
