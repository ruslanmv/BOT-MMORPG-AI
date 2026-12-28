"""Made-up big maps for the real teleport code (outdoor_map/teleport.py ``go`` and ``Areas``): how many new places does she reach? Dev only, no game.

    python devtools/map_jumps/play.py FIRST END [today,route] [OUT.jsonl] [--jumps 40]

BOT's numbers (2026-12-28): 60 waypoints 80 to 300 big-map pixels apart, a third locked, a third of the rest not quiet, the window 1280x720 with her in the middle, nothing clickable right of
x = 940, up to 60 pixels of walking between two jumps, now and then a waypoint is not found on the picture.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "outdoor_map")]
import teleport as tp  # noqa: E402

MISSED, SHAKE = 0.08, 1.0  # a waypoint on the picture is not found; pixels
ICONS = dict.fromkeys(tp.ICONS)


class Map:
    def __init__(self, seed: int, n: int = 60):
        r = self.r = np.random.default_rng(seed)
        at = [np.zeros(2)]
        while (
            len(at) < n
        ):  # each new one 80 to 300 from another one, none nearer than 80 to any
            a, d = r.uniform(0, 2 * np.pi), r.uniform(80, 300)
            p = at[int(r.integers(len(at)))] + d * np.array([np.cos(a), np.sin(a)])
            if np.hypot(*(np.array(at) - p).T).min() >= 80:
                at.append(p)
        self.at = np.array(at) - at[0]
        self.unlocked = r.random(n) > 1 / 3
        self.quiet = r.random(n) > 1 / 3
        self.unlocked[0] = self.quiet[0] = True
        self.pos, self.state, self.panel = self.at[0].copy(), "walk", None
        self.landed, self.asked = [0], 0

    def walk(self):
        a, d = self.r.uniform(0, 2 * np.pi), self.r.uniform(0, 60)
        self.pos = self.pos + d * np.array([np.cos(a), np.sin(a)])

    def points(self, *_a):
        """As find_waypoints: the unlocked ones on the screen."""
        out = []
        for p, ok in zip(self.at, self.unlocked):
            x, y = p - self.pos + tp.PLAYER
            if ok and 60 < x < 1270 and 10 < y < 710 and self.r.random() > MISSED:
                out.append((float(x + self.r.normal(0, SHAKE)), float(y + self.r.normal(0, SHAKE))))  # fmt: skip
        return out

    def send(self, what, **k):
        if what == "key" and k["name"] == "m":
            self.state = "map"
        elif what == "click" and self.state == "map":
            here = np.array([k["x"], k["y"] + 2]) - tp.PLAYER + self.pos
            d = np.hypot(*(self.at - here).T)
            i = int(np.argmin(np.where(self.unlocked, d, 1e9)))
            if d[i] < 15:
                self.state, self.panel = "panel", i
                self.asked += 1
        elif what == "key" and k["name"] == "f" and self.state == "panel":
            self.state, self.pos = "walk", self.at[self.panel].copy()
            self.landed.append(self.panel)
        elif what == "key" and k["name"] == "escape":
            self.state = {"panel": "map", "map": "walk"}.get(self.state, "menu")
        return {"ok": True}

    def reachable(self) -> int:
        """Quiet unlocked waypoints that can be reached by clicks at all, jumping only to quiet ones, without walking."""
        seen, todo = {0}, [0]
        while todo:
            off = self.at - self.at[todo.pop()]
            d = np.hypot(*off.T)
            for i in np.flatnonzero(self.unlocked & self.quiet & (d >= tp.NEAR) & (d <= tp.FAR) & (off[:, 0] <= 300) & (np.abs(off[:, 1]) < 350)):  # fmt: skip
                if int(i) not in seen:
                    seen.add(int(i))
                    todo.append(int(i))
        return len(seen) - 1


def one(job) -> dict:
    name, seed, jumps = job
    m, tries, fails, row, worst = Map(seed), 0, 0, 0, 0
    kind = tp.Areas if name == "today" else __import__("route").Areas
    with tempfile.TemporaryDirectory() as d, mock.patch.multiple(tp, map_open=lambda i, _c: i in ("map", "panel"), panel_open=lambda i, _c: i == "panel", find_waypoints=m.points):  # fmt: skip
        path, curve = Path(d) / "area.json", []
        while len(m.landed) - 1 < jumps and tries < 4 * jumps:
            areas = kind(path)  # a new run reads the file again
            if areas.area in areas.done or areas.on_the_way:
                pass  # jumps on at once
            else:
                m.walk()
                areas.used_up()
            tries += 1
            r = tp.go(m.send, lambda: m.state, ICONS, areas, lambda s: s == "walk", lambda s: None, safe=lambda _p: bool(m.quiet[m.panel]))  # fmt: skip
            assert m.state == "walk", m.state
            if r["ok"]:
                row = 0
                curve.append(len(set(m.landed)) - 1)
            else:
                fails, row = fails + 1, row + 1
                m.walk()  # a minute passes
                worst = max(worst, row)
            if row >= 12:
                break
    assert all(m.quiet[i] and m.unlocked[i] for i in m.landed), (
        "landed where it is not quiet"
    )
    new = len(set(m.landed)) - 1
    return {"way": name, "map": seed, "new": new, "possible": m.reachable(), "jumps": len(m.landed) - 1, "known": len(m.landed) - 1 - new, "failed": fails, "asked": m.asked,
            "stuck": row >= 12, "after10": curve[9] if len(curve) > 9 else new, "after20": curve[19] if len(curve) > 19 else new, "loop": most_in_a_row(m.landed)}  # fmt: skip


def most_in_a_row(landed) -> int:
    """The longest stretch of jumps without a new place, before the last new one."""
    seen, run, best = set(), 0, 0
    for i in landed:
        if i in seen:
            run += 1
        else:
            seen.add(i)
            best, run = max(best, run), 0
    return best


def table(rows) -> None:
    for name in dict.fromkeys(r["way"] for r in rows):
        x = [r for r in rows if r["way"] == name]

        def s(k, x=x) -> float:
            return float(np.mean([r[k] for r in x]))

        print(f"{name:7} {len(x)} maps: new {s('new'):.1f} of {s('possible'):.1f} possible (after 10 jumps {s('after10'):.1f}, 20: {s('after20'):.1f}), jumps {s('jumps'):.1f}, onto known ground {s('known'):.1f}, "
              f"tries failed {s('failed'):.1f}, panels asked a jump {sum(r['asked'] for r in x) / max(1, sum(r['jumps'] for r in x)):.2f}, stuck for good {sum(r['stuck'] for r in x)} "
              f"(of them with places left {sum(r['stuck'] and r['new'] < r['possible'] for r in x)}), longest row without a new place {s('loop'):.1f}")  # fmt: skip


def compare(files) -> None:
    """The two ways on the same maps, from one or more OUT.jsonl."""
    rows = [json.loads(x) for f in files for x in Path(f).read_text().splitlines()]
    table(rows)
    a, b = ({r["map"]: r for r in rows if r["way"] == n} for n in ("today", "route"))
    dice = np.random.default_rng(1)
    for k in ("new", "after10", "after20", "failed"):
        d = np.array([b[m][k] - a[m][k] for m in a], float)
        v = [d[dice.integers(0, len(d), len(d))].mean() for _ in range(4000)]
        print(f"{k:8} route against today {d.mean():+.2f} (95 % range {np.percentile(v, 2.5):+.2f} to {np.percentile(v, 97.5):+.2f}), better on {int((d > 0).sum())}, worse on {int((d < 0).sum())} of {len(d)} maps")  # fmt: skip


if __name__ == "__main__":
    if sys.argv[1:2] == ["compare"]:
        sys.exit(compare(sys.argv[2:]))
    args = sys.argv[1:]
    jumps = 40
    if "--jumps" in args:
        i = args.index("--jumps")
        jumps, args = int(args[i + 1]), args[:i] + args[i + 2 :]
    if len(args) < 2:
        sys.exit(__doc__)
    names = args[2].split(",") if len(args) > 2 else ["today"]
    out = Path(args[3]) if len(args) > 3 else None
    if out and out.exists():
        sys.exit(f"{out} is already there: the test is played once")
    rows = [one((n, s, jumps)) for s in range(int(args[0]), int(args[1])) for n in names]  # fmt: skip
    if out:
        out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    table(rows)
