"""Practice check of the three modes with fighting switched on: paths, chests, things to pick up, enemies. Made-up worlds, no game.

    python devtools/outdoor_map/checks/modes_compare.py 461-462 [seconds] [modes]

The fighter is level 20. Six enemies stand along the path: levels 8 (weak for every mode), 14 (only berserker may fight it) and 30
(nobody may). They notice her within 9 small-map pixels, hit when close and fall after 6 or 9 clicks. ``bad_fights``: clicks near a
level-30 enemy before it hit her. Not a Genshin result: it finds mistakes in the logic.
"""

from __future__ import annotations

import contextlib
import json
import math
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
import chest_compare as cc  # noqa: E402
import path_compare as pc  # noqa: E402

d, pretend = pc.d, pc.pretend
MINE, LEVELS = 20, (8, 14, 30, 8, 14, 8)


class World(pc.World):
    def __init__(self, seed):
        super().__init__(seed)
        r = np.random.default_rng(seed + 11000)
        side = lambda i, far: self.line[i] + r.uniform(-far, far, 2)  # noqa: E731
        self.chests = [side(i, 16) for i in (15, 40, 65, 95)]
        self.things = [side(i, 4) for i in range(8, 120, 14)]
        self.opened, self.picked = [], 0
        self.foes = [{"at": side(i, 5), "level": v, "left": 6 if v < 10 else 9, "awake": False, "next": 0.0}
                     for i, v in zip((20, 34, 50, 62, 78, 100), LEVELS)]  # fmt: skip
        for f in self.foes:
            f["home"], f["whole"] = f["at"].copy(), f["left"]
        self.hp, self.lowest, self.clicks, self.bad, self.beaten, self.last = 1.0, 1.0, 0, 0, [], 0.0  # fmt: skip

    near = cc.World.near

    def thing(self):
        return next((i for i, p in enumerate(self.things) if np.hypot(*(p - self.pos)) < 3), None)  # fmt: skip

    def tick(self):
        dt, self.last = self.t - self.last, self.t
        pass  # health never comes back by itself
        for f in self.foes:
            v = self.pos - f["at"]
            far = float(np.hypot(*v))
            f["awake"] = far < 9 or (f["awake"] and np.hypot(*(self.pos - f["home"])) < 22)  # fmt: skip
            if f["awake"] and far > 2.5:
                f["at"] = f["at"] + v / far * min(far, 0.8 * pretend.SPEED * dt)
            if f["awake"] and far < 4 and self.t >= f["next"]:
                self.hp -= 0.03 if f["level"] < 10 else 0.05 if f["level"] < 20 else 0.15
                f["next"] = self.t + 1.5
                f["hit"] = True
        self.lowest = min(self.lowest, self.hp)

    def bars(self):
        out = []
        for f in self.foes:
            v = f["at"] - self.pos
            turn = (math.degrees(math.atan2(v[0], -v[1])) - self.cam + 180) % 360 - 180
            if abs(turn) < 38 and np.hypot(*v) < 14:
                x = 0.5 + turn / 80
                half = 0.02 * max(0.15, f["left"] / f["whole"])
                out.append((np.hypot(*v), f["level"], (x - half, 0.3, x + half, 0.31)))
        return sorted(out)

    def send(self, what, watch=None, **k):
        if what == "key" and k.get("name") == "f":
            c = self.near(cc.OPEN)
            if c is not None:
                self.opened.append(next(i for i, q in enumerate(self.chests) if q is c))
            elif (i := self.thing()) is not None:
                self.things.pop(i)
                self.picked += 1
        if what == "click":
            self.clicks += 1
            f = min(self.foes, key=lambda f: np.hypot(*(f["at"] - self.pos)), default=None)  # fmt: skip
            if f and np.hypot(*(f["at"] - self.pos)) < 5 and self.bars():
                self.bad += f["level"] == 30 and not f.get("hit")
                f["left"] -= 1
                if f["left"] <= 0:
                    self.beaten.append(f["level"])
                    self.foes = [g for g in self.foes if g is not f]
        return super().send(what, watch, **k)


def run(seed, mode, seconds, w=None, memory=None, press=("chest", "item")):
    """``w``: go on in this world; ``memory``: where the map is kept; ``press``: what F may take."""
    w, real = w or World(seed), pretend.Stream.latest

    def latest(self, *a, **k):
        full = real(self, *a, **k)
        w.tick()
        return cc.paint(full, w)

    def bar(_f):
        b = np.full((10, 200, 3), (60, 60, 60), np.uint8)
        b[:, : max(1, round(200 * w.hp))] = (60, 230, 150) if w.hp > 0.3 else (60, 60, 230)  # fmt: skip
        return {"health": b}

    panel = lambda: "chest" if w.near(cc.OPEN) is not None else "item" if w.thing() is not None else None  # noqa: E731  # fmt: skip
    level = lambda *a: (w.bars() or [(0, None)])[0][1]  # noqa: E731
    with tempfile.TemporaryDirectory() as t:
        icons = Path(t) / "icons"
        icons.mkdir()
        cv2.imwrite(str(icons / "chest_marker.png"), cc.ICON)
        a = types.SimpleNamespace(memory=memory, seconds=seconds, out=Path(t) / "run", chests=True, calibration=str(Path(t) / "c"), fight=True, level=MINE,
                                  room=2, reader=types.SimpleNamespace(look=lambda *_: None, level=level), mode=mode)  # fmt: skip
        a.mode_says = d.modes.apply(a, mode)
        a.out.mkdir()
        cal = types.SimpleNamespace(crop=w.crop, boxes=bar, layout=None)
        clock, live = pretend._clock(w), d.live
        with contextlib.ExitStack() as stack:
            for patch in (
                mock.patch.object(d, "ICONS", icons),
                mock.patch.object(pretend.Stream, "latest", latest),
                mock.patch.object(live, "bars_checked", lambda *a: True),
                mock.patch.object(live, "meetings_checked", lambda *a: True),
                mock.patch.object(live.healthbar, "find", lambda full, *_: [b[2] for b in w.bars()]),  # fmt: skip
                mock.patch.object(d.detect, "f_prompt", lambda full: (0, 0, 1.0) if panel() else None),  # fmt: skip
                mock.patch.object(d.detect, "prompt_crop", lambda full, at: np.zeros((48, 320, 3), np.uint8)),  # fmt: skip
                mock.patch.object(d.detect, "prompt_kind", lambda row, kinds: panel()),
                mock.patch.object(d.pr, "checked", lambda folder, kinds: set(press)),
            ):
                stack.enter_context(patch)
            s = d.run(a, cal, w.send, pretend.Stream(w, 0.1), clock=clock.perf_counter, sleep=clock.sleep)  # fmt: skip
        if (a.out / "error.txt").exists():
            raise SystemExit((a.out / "error.txt").read_text())
    return {"world": seed, "mode": mode, "minutes": round(w.t / 60, 1), "new": s["new_squares_this_run"], "chests": len(w.opened), "items": w.picked,
            "beaten": w.beaten, "clicks": w.clicks, "bad_fights": int(w.bad), "lowest_health": round(w.lowest, 2), "survival": {k: s["survival"][k] for k in ("fights", "won", "left", "meetings")}, **({"farming": s["farming"]} if "farming" in s else {}),
            "stopped": s["stopped"][:90]}  # fmt: skip


if __name__ == "__main__":
    lo, hi = (int(v) for v in sys.argv[1].split("-"))
    seconds = float(sys.argv[2]) if len(sys.argv) > 2 else 180
    names = sys.argv[3].split(",") if len(sys.argv) > 3 else list(d.modes.MODES)
    for seed in range(lo, hi + 1):
        for mode in names:
            print(json.dumps(run(seed, mode, seconds)), flush=True)
