"""Made-up big maps that behave like a game's: buttons over the map, a drag that is not one to one, gliding, edges, moving clouds, a glowing mark.

python devtools/map_helper/made_up_maps.py --maps 1-20 --work 3
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import map_helper as mh  # noqa: E402

PIN = np.array([[0, -11], [8, 0], [0, 11], [-8, 0]])


def land(dice, w: int, h: int) -> np.ndarray:
    """Sea, land, roads: large plain parts and few details, as on a drawn map."""
    f = np.zeros((h, w), np.float32)
    for size, much in ((700, 1.0), (220, 0.5), (60, 0.22), (16, 0.07)):
        s = dice.random((h // size + 3, w // size + 3)).astype(np.float32)
        f += much * cv2.resize(s, (w, h), interpolation=cv2.INTER_CUBIC)
    f = (f - f.min()) / np.ptp(f)
    sea = f < np.quantile(f, dice.uniform(0.2, 0.45))
    pic = np.stack([90 + 60 * f, 110 + 90 * f, 100 + 90 * f], -1)
    pic[sea] = (150, 130, 90)
    lines = (np.abs((f * 14) % 1 - 0.5) < 0.04) & ~sea
    pic[lines] -= 25
    pic = pic.clip(0, 255).astype(np.uint8)
    for _ in range(12):
        p = np.cumsum(np.r_[[dice.uniform((0, 0), (w, h))], dice.normal(0, 130, (14, 2))], 0)  # fmt: skip
        cv2.polylines(pic, [p.astype(np.int32)], False, (170, 205, 220), 3, cv2.LINE_AA)
    return pic


class Game:
    """The open map of one made-up game."""

    def __init__(self, seed: int, w: int = 4600, h: int = 3000):
        self.dice = dice = np.random.default_rng(seed)
        self.pic, self.wide, self.high = land(dice, w, h), w, h
        self.marks = []
        while len(self.marks) < 45:
            q = dice.uniform((60, 60), (w - 60, h - 60))
            if all(np.hypot(*(q - m[0])) > 45 for m in self.marks):
                self.marks.append((q, "statue" if len(self.marks) % 8 == 0 else "checkpoint"))  # fmt: skip
        self.gain = dice.uniform(0.75, 1.3)
        self.glide, self.lost_drags = dice.uniform(0, 60), 0.04
        self.her = dice.uniform((900, 600), (w - 900, h - 600))
        self.at, self.rest, self.t = self.her.copy(), np.zeros(2), 0
        self.glow = int(dice.integers(45))
        self.clouds = cv2.GaussianBlur(dice.random((900, 1500)).astype(np.float32), (0, 0), 60)  # fmt: skip
        self.clouds = (self.clouds - self.clouds.min()) / np.ptp(self.clouds)

    def open(self):
        self.at, self.rest = self.her.copy(), np.zeros(2)

    def _keep(self):
        self.at = np.clip(self.at, (640, 360), (self.wide - 640, self.high - 360))

    def drag(self, x1, y1, x2, y2) -> bool:
        assert math.dist((x1, y1), (x2, y2)) >= 39, "that would be a click"
        assert all(89.9 <= x <= 1170.1 for x in (x1, x2)) and all(89.9 <= y <= 630.1 for y in (y1, y2)), (x1, y1, x2, y2)  # fmt: skip
        if self.dice.random() > self.lost_drags:
            d = np.array([x1 - x2, y1 - y2])
            self.at = self.at + d * self.gain
            self.rest = d / np.hypot(*d) * self.glide
            self._keep()
        return True

    def wait(self, s):
        go = 1 - math.exp(-s / 0.12)
        self.at = self.at + self.rest * go
        self.rest = self.rest * (1 - go)
        self._keep()

    def shot(self) -> np.ndarray:
        self.t += 1
        x, y = np.round(self.at).astype(int)
        im = self.pic[y - 360 : y + 360, x - 640 : x + 640].copy()
        for i, (q, kind) in enumerate(self.marks):
            p = np.round(q - (x - 640, y - 360)).astype(int)
            if (p > -20).all() and (p < (1300, 740)).all():
                if i == self.glow:
                    cv2.circle(im, tuple(map(int, p)), 16 + self.t % 5, (240, 250, 250), 2, cv2.LINE_AA)  # fmt: skip
                cv2.fillPoly(im, [PIN + p], (235, 235, 235) if kind == "statue" else (230, 170, 40), cv2.LINE_AA)  # fmt: skip
                cv2.polylines(im, [PIN + p], True, (30, 30, 30), 1, cv2.LINE_AA)
        o = self.t * 7 % 180
        c = self.clouds[o : o + 720, o : o + 1280, None]
        im = im * (1 - 0.3 * c) + 255 * 0.3 * c + self.dice.normal(0, 2.0, im.shape)
        im = im.clip(0, 255).astype(np.uint8)
        im[:52] = im[:52] // 3  # bar and buttons do not move with the map
        cv2.rectangle(im, (10, 200), (50, 500), (40, 40, 40), -1)
        cv2.rectangle(im, (1210, 300), (1270, 700), (225, 225, 225), -1)
        cv2.rectangle(im, (70, 610), (330, 655), (60, 50, 50), -1)
        return im

    def find(self, _img) -> list:
        """A finder as good as the real one: misses one in twenty, sees a wrong one now and then."""
        out = []
        for q, kind in self.marks:
            p = q - self.at + (640, 360)
            if 60 < p[0] < 1200 and 60 < p[1] < 660 and self.dice.random() > 0.05:
                out.append((*(p + self.dice.normal(0, 1.0, 2)), kind))
        if self.dice.random() < 0.05:
            out.append((*self.dice.uniform((90, 90), (1170, 630)), "checkpoint"))
        return out


def play(seed: int) -> dict:
    """Look at the whole map; then ten times: open it again and bring a checkpoint far away onto the screen."""
    g = Game(seed)
    look = mh.Look(find=g.find, kinds=("checkpoint", "statue"))
    with tempfile.TemporaryDirectory(prefix="map-") as tmp:
        a = mh.Atlas(tmp, look)
        s = mh.Scroller(a, g.drag, g.shot, g.wait)
        first = s.open()
        r = s.survey(most=120)
        real = np.array([q for q, _ in g.marks]) - g.her
        have = [m for m in a.marks if m["seen"] >= 2]
        gap = [float(np.hypot(*(real - m["at"]).T).min()) for m in have]
        known = sum(any(np.hypot(*(q - m["at"])) < 12 for m in a.marks) for q in real)
        a.save()
        out = {"map": seed, "opened": first["ok"], "survey": r.get("why") or ("whole map" if r.get("done") else "parts skipped" if r["skipped"] and r["drags"] < 120 else "120 drags"), "survey_drags": r["drags"],
               "known": known, "of": len(real), "not_there": sum(v > 12 for v in gap), "tries": 0, "brought": 0, "wrong": 0, "drags": [], "best": [], "why": []}  # fmt: skip
        for i in np.argsort(-np.hypot(*real.T))[::4][:10]:
            g.her = np.clip(g.her + g.dice.normal(0, 150, 2), (640, 360), (g.wide - 640, g.high - 360))  # fmt: skip
            g.open()
            zero = g.marks[0][0] - real[0]
            a = mh.Atlas(tmp, look)  # a new run: only what was written down
            s = mh.Scroller(a, g.drag, g.shot, g.wait)
            m = a.nearest(real[i])
            out["tries"] += 1
            r = s.open()
            if not r["ok"] or m is None:
                out["why"].append(r.get("why", "no mark"))
                continue
            d = np.abs(np.subtract(m["at"], a.at)) - (540, 270)
            r = s.bring_mark(m)
            if not r["ok"]:
                out["why"].append(r["why"])
                continue
            q = g.at + (r["x"] - 640, r["y"] - 360) - zero
            ok = np.hypot(*(real - q).T).min() < 12
            out["brought" if ok else "wrong"] += 1
            out["drags"].append(r["drags"])
            out["best"].append(int(max(0, np.ceil((d / (np.array(look.step) * g.gain)).max()))))  # fmt: skip
        return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--maps", required=True)
    ap.add_argument("--work", type=int, default=3)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.out and a.out.exists():
        raise SystemExit(f"{a.out} is already there: the test is played once")
    lo, hi = map(int, (a.maps + "-" + a.maps).split("-")[:2])
    with ProcessPoolExecutor(a.work) as pool:
        rows = []
        for r in pool.map(play, range(lo, hi + 1)):
            rows.append(r)
            if not a.out:
                print(json.dumps(r)[:420], flush=True)
    tries = sum(r["tries"] for r in rows)
    drags, best = (np.concatenate([r[k] for r in rows]) for k in ("drags", "best"))
    out = {"maps": len(rows), "whole_map": sum(r["survey"] == "whole map" for r in rows), "survey_drags": float(np.median([r["survey_drags"] for r in rows])),
           "known": round(sum(r["known"] for r in rows) / sum(r["of"] for r in rows), 3), "not_there": sum(r["not_there"] for r in rows), "tries": tries,
           "brought": round(sum(r["brought"] for r in rows) / tries, 3), "wrong": sum(r["wrong"] for r in rows), "drags": round(float(drags.mean()), 2), "at_best": round(float(best.mean()), 2),
           "at_most_2_more": round(float((drags <= best + 2).mean()), 3), "why_not": sorted({w for r in rows for w in r["why"]} | {r["survey"] for r in rows})}  # fmt: skip
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps({"sum": out, "maps": rows}, indent=0))
    print(json.dumps(out))


if __name__ == "__main__":
    cv2.setNumThreads(1)
    main()
