"""Practice check: does following the chest marker reach more chests, and what does it cost? Made-up worlds and a made-up marker, no game.

    python devtools/outdoor_map/checks/chest_compare.py 401-404 [seconds]

The marker shows within 45 small-map pixels of a chest; the panel within 3. Not a Genshin result.
"""

from __future__ import annotations

import contextlib
import json
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import chest_marker as cm  # noqa: E402
import detect  # noqa: E402
import drive_explore as d  # noqa: E402
import pretend  # noqa: E402

SEE, OPEN = 45.0, 3.0


def icon():
    im = np.full((26, 28), 90, np.uint8)
    cv2.fillPoly(im, [np.array([(14, 1), (26, 13), (14, 24), (1, 13)])], 130)
    cv2.rectangle(im, (8, 9), (19, 17), 245, -1)
    cv2.line(im, (8, 12), (19, 12), 100, 1)
    return im


ICON = icon()


class World(pretend.World):
    def __init__(self, seed, chests=12):
        super().__init__(seed)
        r = np.random.default_rng(seed + 9000)
        self.chests = []
        while len(self.chests) < chests:
            p = self.pos + r.uniform(-170, 170, 2)
            far = all(np.hypot(*(p - q)) > 45 for q in [self.pos, *self.chests])
            if far and self.free(p) and not self.wet(p):
                self.chests.append(p)
        self.opened = []

    def near(self, r):
        left = [c for i, c in enumerate(self.chests) if i not in self.opened]
        c = min(left, key=lambda c: np.hypot(*(c - self.pos)), default=None)
        return c if c is not None and np.hypot(*(c - self.pos)) < r else None

    def send(self, what, watch=None, **k):
        if what == "key" and k.get("name") == "f" and (c := self.near(OPEN)) is not None:  # fmt: skip
            self.opened.append(next(i for i, q in enumerate(self.chests) if q is c))
        return super().send(what, watch, **k)


def paint(full, world):
    """The marker as the game shows it: over the chest, or at the edge while the chest is out of sight."""
    c = world.near(SEE)
    if c is None:
        return full
    v = c - world.pos
    side = (np.degrees(np.arctan2(v[0], -v[1])) - world.cam + 180) % 360 - 180
    x = int(np.clip(640 + side / cm.DEGREES_PER_PIXEL, 125, 1115))
    y = 640 if abs(side) > 110 else 330
    big = cv2.resize(ICON, None, fx=1.5, fy=1.5)
    h, w = big.shape
    x0, y0 = int(x * 1.5) - w // 2, int(y * 1.5) - h // 2
    full[y0 : y0 + h, x0 : x0 + w] = big[..., None]
    return full


def run(seed: int, seconds: float, follow: bool) -> dict:
    w = World(seed)
    real = pretend.Stream.latest
    with tempfile.TemporaryDirectory() as t:
        icons = Path(t) / "icons"
        icons.mkdir()
        cv2.imwrite(str(icons / "chest_marker.png"), ICON)
        cal = Path(t) / "c.json"
        names = lambda **k: types.SimpleNamespace(**k)  # noqa: E731
        args = names(memory=None, seconds=seconds, out=Path(t) / "run", chests=True, chest_marker=follow, calibration=str(cal))  # fmt: skip
        args.out.mkdir()
        clock = pretend._clock(w)
        with contextlib.ExitStack() as stack:
            for patch in (
                mock.patch.object(d, "ICONS", icons),
                mock.patch.object(pretend.Stream, "latest", lambda self, *a, **k: paint(real(self, *a, **k), self.world)),  # fmt: skip
                mock.patch.object(detect, "f_prompt", lambda full: (0, 0, 1.0) if w.near(OPEN) is not None else None),  # fmt: skip
                mock.patch.object(detect, "prompt_crop", lambda full, at: np.zeros((48, 320, 3), np.uint8)),  # fmt: skip
                mock.patch.object(detect, "prompt_kind", lambda row, kinds: "chest"),
                mock.patch.object(d.pr, "checked", lambda folder, kinds: {"chest"}),
            ):
                stack.enter_context(patch)
            s = d.run(args, pretend._cal(w), w.send, pretend.Stream(w, 0.1), clock=clock.perf_counter, sleep=clock.sleep)  # fmt: skip
        if (args.out / "error.txt").exists():
            raise SystemExit((args.out / "error.txt").read_text())
    return {"world": seed, "follow": follow, "opened": len(w.opened), "new": s["new_squares_this_run"], "in_water_s": round(w.swam / 10, 1), "marker": s.get("chest_marker"), "stopped": s["stopped"][:60]}  # fmt: skip


if __name__ == "__main__":
    lo, hi = (int(v) for v in sys.argv[1].split("-"))
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 180
    for seed in range(lo, hi + 1):
        for follow in (False, True):
            print(json.dumps(run(seed, seconds, follow)), flush=True)
