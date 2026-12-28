"""Scroll a game's big map, remember it, and bring a known checkpoint onto the screen (design and rule: README.md; dev only).

Works from the map picture alone, so it is not tied to one game: a ``Look`` says where the map is on the screen and which icons are checkpoints.
It moves the open map by dragging and never clicks. When it is not sure where it is, it says so and stops.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import cv2
import numpy as np

SAME = 12.0  # two marks of one kind closer than this are the same one
HALF = 2  # pictures are compared at half size
PATCH = (72, 56)  # of the half-size picture
AGREE, SURE = (
    4,
    0.62,
)  # patches that must agree on one shift, and how well each must fit
LOST = "not sure where this is"
KEYFRAME = 260.0  # a view this far from every kept one is kept too


@dataclass
class Look:
    """What is special about one game's map screen (pictures ``size`` pixels large)."""

    find: Callable = (
        lambda img: []
    )  # picture -> [(x, y, kind)] of the checkpoints on it
    size: tuple = (1280, 720)
    box: tuple = (60, 60, 1200, 660)  # the map without the buttons at its edges
    click: tuple = (90, 90, 1170, 630)  # where a click meets a mark for certain
    step: tuple = (620, 340)  # longest way in one go: enough of the old view must stay
    kinds: tuple = field(default=("checkpoint",))


def grey(img, look: Look) -> np.ndarray:
    if img.shape[1] != look.size[0]:
        img = cv2.resize(img, look.size, interpolation=cv2.INTER_AREA)
    x0, y0, x1, y1 = look.box
    g = cv2.cvtColor(img[y0:y1, x0:x1], cv2.COLOR_BGR2GRAY)
    return cv2.resize(g, None, fx=1 / HALF, fy=1 / HALF, interpolation=cv2.INTER_AREA)


def shift(a, b, guess=None):
    """How far the map moved from view ``a`` to view ``b`` in screen pixels (x, y), or None. Patches with something on them look for themselves in
    the other view; several must agree. One that finds itself in two places is not asked. ``guess``: look there first, which is much quicker."""
    if guess is not None:
        s = _shift(a, b, np.asarray(guess, float) / HALF)
        if s is not None:
            return s
    return _shift(a, b, None)


def _shift(a, b, guess, reach: int = 45):
    w, h = PATCH
    high, wide = b.shape
    places = [(x, y) for y in np.linspace(0, a.shape[0] - h, 6).astype(int) for x in np.linspace(0, a.shape[1] - w, 9).astype(int)]  # fmt: skip
    votes, asked = [], 0
    for k in np.argsort(
        np.arange(len(places)) * 11 % len(places)
    ):  # spread over the view
        x, y = places[k]
        p = a[y : y + h, x : x + w]
        x0, y0, x1, y1 = 0, 0, wide, high
        if guess is not None:
            gx, gy = x + guess[0], y + guess[1]
            x0, y0 = int(max(0, gx - reach)), int(max(0, gy - reach))
            x1, y1 = int(min(wide, gx + w + reach)), int(min(high, gy + h + reach))
        if x1 - x0 < w + 8 or y1 - y0 < h + 8 or p.std() < 5:
            continue
        r = cv2.matchTemplate(b[y0:y1, x0:x1], p, cv2.TM_CCOEFF_NORMED)
        asked += 1
        _, top, _, (bx, by) = cv2.minMaxLoc(r)
        if top >= SURE:
            r[max(0, by - 6) : by + 7, max(0, bx - 6) : bx + 7] = -1
            if r.max() <= top - 0.08:
                votes.append((x0 + bx - x, y0 + by - y))
        if len(votes) >= AGREE and asked % 3 == 0:
            n, second, at = _count(votes)
            if n >= AGREE + 3 and n >= 3 * second:
                return at
    if len(votes) < AGREE:
        return None
    n, second, at = _count(votes)
    # what stands still on the screen agrees on (0, 0): only a clear majority counts
    return at if n >= AGREE and n >= 2 * second else None


def _count(votes) -> tuple:
    """(patches that agree, the next largest group, the shift in screen pixels)."""
    v = np.array(votes, float)
    near = np.hypot(*(v[:, None] - v[None]).transpose(2, 0, 1)) <= 2.0
    k = int(near.sum(1).argmax())
    rest = near[~near[k]]
    return int(near[k].sum()), int(rest.sum(1).max()) if len(rest) else 0, tuple(float(q) * HALF for q in v[near[k]].mean(0))  # fmt: skip


class Atlas:
    """The map as far as it was looked at. World pixels: the middle of the very first view is (0, 0)."""

    def __init__(self, folder, look: Look):
        self.folder, self.look = Path(folder), look
        p = self.folder / "atlas.json"
        d = json.loads(p.read_text()) if p.exists() else {}
        self.marks = d.get("marks", [])  # {"at", "kind", "name", "seen", "missed"}
        self.views = d.get("views", [])  # middles of the kept views
        self.looked = d.get(
            "looked", [[0.0, 0.0]]
        )  # from here everything around was looked at
        self.walls = d.get("walls", {})  # side -> how far the map goes
        self.pics = [cv2.imread(str(self.folder / f"view_{i:04d}.png"), 0) for i in range(len(self.views))]  # fmt: skip
        self.at, self.last = (
            None,
            None,
        )  # the middle of the view, and the last view known for certain

    def save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        for i, pic in enumerate(self.pics):
            f = self.folder / f"view_{i:04d}.png"
            if not f.exists():
                cv2.imwrite(str(f), pic)
        (self.folder / "atlas.json").write_text(json.dumps({"marks": self.marks, "views": self.views, "looked": self.looked, "walls": self.walls}))  # fmt: skip

    def where(self, img, near=None):
        """The middle of this view in the world, or None. ``near``: about there; the kept views beside it are asked first and must overlap."""
        g = grey(img, self.look)
        if not self.views:
            self.views.append([0.0, 0.0])
            self.pics.append(g)
            self.at = np.zeros(2)
            self.last = (self.at, g)
            return self.at
        order = range(len(self.views))
        guess = near if near is not None else self.at
        if guess is not None:
            order = sorted(order, key=lambda i: float(np.hypot(*np.subtract(self.views[i], guess))))  # fmt: skip
        if near is not None:
            order = [i for i in order[:6] if (np.abs(np.subtract(self.views[i], near)) < (950, 450)).all()]  # fmt: skip
        got = []
        if near is not None and self.last is not None:
            s = shift(self.last[1], g, self.last[0] - near)
            if s is not None:
                got.append(self.last[0] - s)
        for i in order:
            s = shift(self.pics[i], g) if near is None else shift(self.pics[i], g, np.subtract(self.views[i], near))  # fmt: skip
            if s is not None:
                got.append(np.subtract(self.views[i], s))
                if len(got) == 3:
                    break
        if not got:
            return None
        if len(got) > 1 and np.ptp(np.array(got), 0).max() > 12:
            return None  # they contradict each other
        at = np.mean(got, 0)
        if near is not None and np.hypot(*(at - near)) > 250:
            return None
        self.at, self.last = at, (at, g)
        if min(float(np.hypot(*(at - v))) for v in self.views) > KEYFRAME:
            self.views.append([round(float(q), 1) for q in at])
            self.pics.append(g)
        return at

    # -- from the screen to the world and back
    def screen(self, world) -> tuple:
        x, y = np.subtract(world, self.at) + np.array(self.look.size) / 2
        return float(x), float(y)

    def world(self, x, y) -> np.ndarray:
        return self.at + (x, y) - np.array(self.look.size) / 2

    def on(self, world, box) -> bool:
        x, y = self.screen(world)
        return box[0] <= x <= box[2] and box[1] <= y <= box[3]

    def note(self, img) -> int:
        """Write down the checkpoints on this view; one that should be here and was not found three times is taken out. Returns how many are new."""
        seen, new = [], 0
        for x, y, kind in self.look.find(img):
            w = self.world(x, y)
            seen.append((w, kind))
            for m in self.marks:
                if m["kind"] == kind and np.hypot(*(w - m["at"])) < SAME:
                    n = min(m["seen"], 9)
                    m["at"] = [round(float(q), 1) for q in (np.array(m["at"]) * n + w) / (n + 1)]  # fmt: skip
                    m["seen"], m["missed"] = m["seen"] + 1, 0
                    break
            else:
                self.marks.append({"at": [round(float(q), 1) for q in w], "kind": kind, "name": None, "seen": 1, "missed": 0})  # fmt: skip
                new += 1
        for m in self.marks:
            if self.on(m["at"], self.look.click) and not any(k == m["kind"] and np.hypot(*(w - m["at"])) < SAME for w, k in seen):  # fmt: skip
                m["missed"] += 1
        self.marks = [m for m in self.marks if m["missed"] < 3]
        return new

    def nearest(self, world, kinds=None, but=(), least: int = 2) -> dict | None:
        """The checkpoint nearest to a place: where to jump to for a goal. ``but``: places not to be used; ``least``: so often it was seen."""
        all_ = [m for m in self.marks if m["seen"] >= least and (kinds is None or m["kind"] in kinds) and not any(np.hypot(*np.subtract(m["at"], b)) < SAME for b in but)]  # fmt: skip
        return min(all_, key=lambda m: float(np.hypot(*np.subtract(m["at"], world))), default=None)  # fmt: skip

    def named(self, name: str) -> dict | None:
        return next((m for m in self.marks if m["name"] and m["name"].casefold() == name.casefold()), None)  # fmt: skip


class Scroller:
    """Moves the open map. ``drag(x1, y1, x2, y2)`` -> bool and ``shot()`` -> picture or None when the map is not on the screen."""

    def __init__(self, atlas: Atlas, drag, shot, wait=lambda s: None):
        self.a, self.drag, self.shot, self.wait = atlas, drag, shot, wait
        self.short = 1.0  # drags are shorter for a while after getting lost
        self.gain, self.known, self.drags = (
            np.ones(2),
            [False, False],
            0,
        )  # map pixels per dragged pixel

    def open(self) -> dict:
        """First look at the map that was just opened. In many games it opens on her, so this is also where she stands."""
        img = self.shot()
        if img is None:
            return {"ok": False, "why": "the map is not on the screen"}
        if self.a.where(img) is None:
            return {"ok": False, "why": "this part of the map is not known"}
        self.a.note(img)
        return {"ok": True, "at": [float(v) for v in self.a.at]}

    def _grab(self, d) -> tuple:
        """A drag start with no checkpoint near it, so that a drag that turns into a click hits nothing; the whole way stays on the map."""
        x0, y0, x1, y1 = self.a.look.click
        best = None
        for fx in np.linspace(0, 1, 7):
            for fy in np.linspace(0, 1, 5):
                x = max(x0, x0 - d[0]) + fx * (x1 - x0 - abs(d[0]))
                y = max(y0, y0 - d[1]) + fy * (y1 - y0 - abs(d[1]))
                free = min((math.dist((x, y), self.a.screen(m["at"])) for m in self.a.marks), default=999)  # fmt: skip
                if best is None or min(free, 60) > best[0]:
                    best = (min(free, 60), x, y)
        return best[1], best[2]

    def move(self, want) -> dict:
        """Look ``want`` = (x, y) further. {"ok", "went"}; went is what the picture says, not what was asked. Lost after a drag: the same drag
        back, look again, and go on with shorter ones."""
        before = self.a.at.copy()
        r = self._move(want)
        for _ in range(3):
            if r["ok"] or r["why"] != LOST:
                break
            self.short *= 0.7
            back = -np.array(r["dragged"])
            x, y = self._grab(back)
            self.drags += 1
            self.a.at = before
            if not self.drag(x, y, x + back[0], y + back[1]):
                return {"ok": False, "why": "the drag was refused"}
            self.wait(0.7)
            img = self.shot()
            if img is None:
                return {"ok": False, "why": "the map is not on the screen"}
            if self.a.where(img, near=before) is None and self.a.where(img) is None:
                return {"ok": False, "why": LOST}
            r = self._move(want)
            r["back"] = True
        if not r["ok"] and r["why"] == LOST:
            # three times: stay where she knows her way
            self.a.at = before
            back = -np.array(r["dragged"])
            x, y = self._grab(back)
            self.drags += 1
            self.drag(x, y, x + back[0], y + back[1])
            self.wait(0.7)
            img = self.shot()
            r = {"ok": False, "why": LOST, "back": img is not None and (self.a.where(img, near=before) is not None or self.a.where(img) is not None)}  # fmt: skip
        if r["ok"]:
            self.short = min(1.0, self.short * 1.1)
            r["went"] = [float(v) for v in self.a.at - before]
        return r

    def _move(self, want) -> dict:
        look, before = self.a.look, self.a.at.copy()
        far = self.short * np.where(
            self.known, look.step, (400, 240)
        )  # how far a drag goes is not known yet
        d = -np.clip(np.asarray(want, float), -far, far) / self.gain
        x0, y0, x1, y1 = look.click
        d = np.clip(d, (x0 - x1, y0 - y1), (x1 - x0, y1 - y0))  # fmt: skip
        if np.hypot(*d) < 40:
            d = (
                d / max(np.hypot(*d), 1e-6) * 40
            )  # a shorter one could be taken for a click
        x, y = self._grab(d)
        self.drags += 1
        if not self.drag(x, y, x + d[0], y + d[1]):
            return {"ok": False, "why": "the drag was refused"}
        self.wait(0.4)
        for again in range(3):  # it may still be gliding or loading
            img = self.shot()
            if img is None:
                return {"ok": False, "why": "the map is not on the screen"}
            one = self.a.where(img, near=before - d * self.gain)
            if one is None:
                one = self.a.where(img, near=before)
            if one is not None:
                one = one.copy()
                self.wait(0.15)
                two = self.shot()
                still = shift(grey(img, look), grey(two, look), (0, 0)) if two is not None else None  # fmt: skip
                if still is not None and np.hypot(*still) < 2:
                    break
            self.wait(0.3)
        else:
            return {"ok": False, "why": LOST, "dragged": [float(v) for v in d]}
        went = one - before
        for k in (0, 1):
            if abs(d[k]) > 150 and 0.4 < -went[k] / d[k] < 2.5:
                old = 0.5 if self.known[k] else 0.0
                self.gain[k] = old * self.gain[k] - (1 - old) * went[k] / d[k]
                self.known[k] = True
        new = self.a.note(img)
        return {"ok": True, "went": [float(v) for v in went], "asked": [float(v) for v in -d * self.gain], "new": new}  # fmt: skip

    def bring(self, world, most: int = 14) -> dict:
        """Scroll until ``world`` can be clicked: {"ok", "x", "y", "drags"} or why not. Clicks nothing."""
        n, stuck = 0, 0
        while not self.a.on(world, self.a.look.click):
            if n >= most:
                return {"ok": False, "why": "too many drags", "drags": n}
            want = np.subtract(world, self.a.at)
            r = self.move(want)
            n += 1
            if not r["ok"]:
                return {**r, "drags": n}
            gone = float(np.dot(r["went"], want) / max(np.hypot(*want), 1e-6))
            stuck = stuck + 1 if gone < 15 else 0
            if stuck == 2 and self.a.on(world, self.a.look.box):
                break  # right at the map's edge: visible, but never further in
            if stuck == 2:
                return {"ok": False, "why": "the map does not go further that way", "drags": n}  # fmt: skip
        x, y = self.a.screen(world)
        return {"ok": True, "x": x, "y": y, "drags": n}

    def _seen(self, g, dx, dy) -> bool:
        return any(abs(g[0] - v[0]) < dx and abs(g[1] - v[1]) < dy for v in self.a.looked)  # fmt: skip

    def bring_mark(self, m: dict) -> dict:
        """``bring`` for a noted checkpoint, and it must be there on the picture now: a mark seen wrongly once must not be clicked."""
        for _ in range(2):
            r = self.bring(m["at"])
            if not r["ok"]:
                return r
            for _ in range(2):  # the finder may miss it once
                img = self.shot()
                if img is None:
                    return {"ok": False, "why": "the map is not on the screen", "drags": r["drags"]}  # fmt: skip
                for x, y, kind in self.a.look.find(img):
                    if kind == m["kind"] and math.dist((x, y), (r["x"], r["y"])) < SAME:
                        return {**r, "x": float(x), "y": float(y)}
                self.wait(0.2)
        return {"ok": False, "why": "no checkpoint there now", "drags": r["drags"]}

    def survey(self, most: int = 30, enough: Callable = lambda atlas: False) -> dict:
        """Look at the parts nobody has looked at yet, nearest first, until ``enough`` says stop. Edges of the map are remembered."""
        look, n, found, goal, empty = self.a.look, 0, 0, None, 0
        held: dict = {}  # side -> (drags in a row that did not go further, where)
        lost = 0
        # the next place to look from: a little of the old view stays at its edge
        sx, sy = 0.8 * (look.click[2] - look.click[0]), 0.8 * (look.click[3] - look.click[1])  # fmt: skip
        sides = {"right": (sx, 0), "down": (0, sy), "left": (-sx, 0), "up": (0, -sy)}
        while n < most and not enough(self.a):
            if goal is None:
                todo = []
                for v in self.a.looked:
                    for d in sides.values():
                        g, near = np.add(v, d), [0.6 * sx, 0.6 * sy]
                        for name, e in sides.items():
                            k = 0 if e[0] else 1
                            wall, way = self.a.walls.get(name), np.sign(e[k])
                            if wall is not None and (wall - g[k]) * way < 0.3 * abs(e[k]):  # fmt: skip
                                # from the edge itself: what lies in the corner is seen only from there
                                g[k], near[k] = wall, 0.25 * abs(e[k])
                        if not self._seen(g, *near):
                            todo.append(g)
                if not todo:
                    return {"ok": True, "drags": n, "new": found, "done": lost == 0, "skipped": lost}  # fmt: skip
                goal = min(todo, key=lambda g: float(np.hypot(*((g - self.a.at) / look.step))))  # fmt: skip
            want = goal - self.a.at
            r = self.move(want)
            n += 1
            if not r["ok"] and r.get("back") and lost < 6:
                self.a.looked.append([float(q) for q in goal])  # not that way: open sea
                goal, lost = None, lost + 1
                continue
            if not r["ok"]:
                return {**r, "drags": n, "new": found}
            found += r["new"]
            for name, d in sides.items():
                k = 0 if d[0] else 1
                asked, went = r["asked"][k] * np.sign(d[k]), r["went"][k] * np.sign(d[k])  # fmt: skip
                if name in self.a.walls and (self.a.at[k] - self.a.walls[name]) * np.sign(d[k]) > 20:  # fmt: skip
                    del self.a.walls[name]  # she looks beyond it: it was none
                if asked > 60 and went < 0.4 * asked:
                    # a game does not take every drag: three in a row that end at the same place
                    n0, at0 = held.get(name, (0, 0.0))
                    same = n0 and abs(self.a.at[k] - at0) < 8
                    held[name] = (n0 + 1 if same else 1, float(self.a.at[k]))
                    if held[name][0] >= 3:
                        self.a.walls[name] = goal[k] = float(self.a.at[k])
                elif asked > 60:
                    held.pop(name, None)
            at = [round(float(q), 1) for q in self.a.at]
            if not self._seen(self.a.at, 0.5 * sx, 0.5 * sy):
                self.a.looked.append(at)
            near = (np.abs(goal - self.a.at) < (60, 60)).all()
            empty = empty + 1 if np.hypot(*r["went"]) < 15 else 0
            if near or empty == 4:
                self.a.looked.append(at if near else [float(q) for q in goal])
                goal, empty = None, 0
        return {"ok": True, "drags": n, "new": found, "done": False, "skipped": lost}


def fit(pairs, least: float = 60.0) -> dict | None:
    """From another map's places (small map, saved map) to this atlas, from ``pairs`` of the same moments [(there, here)]: size, turn, move.
    ``error``: how far off a pair is when it is left out, in atlas pixels; None when the pairs cannot tell. At least four, spread out."""
    p = np.array([a for a, _ in pairs], float).reshape(-1, 2)
    q = np.array([b for _, b in pairs], float).reshape(-1, 2)
    if len(p) < 4 or np.hypot(*(q - q.mean(0)).T).max() < least:
        return None

    def solve(a, b):
        za, zb = a @ (1, 1j), b @ (1, 1j)
        c = za - za.mean()
        k = (np.conj(c) @ (zb - zb.mean())) / max((np.conj(c) @ c).real, 1e-9)
        return k, zb.mean() - k * za.mean()

    off = []
    for i in range(len(p)):
        rest = np.arange(len(p)) != i
        k, m = solve(p[rest], q[rest])
        off.append(abs(k * complex(*p[i]) + m - complex(*q[i])))
    k, m = solve(p, q)
    return {"size": abs(k), "turn": math.degrees(math.atan2(k.imag, k.real)), "move": [m.real, m.imag], "error": float(np.quantile(off, 0.9))}  # fmt: skip


def there(f: dict, place) -> np.ndarray:
    """A place of the other map in this atlas, with what ``fit`` found."""
    z = complex(*place) * f["size"] * np.exp(1j * math.radians(f["turn"])) + complex(*f["move"])  # fmt: skip
    return np.array([z.real, z.imag])


def back(f: dict, place) -> np.ndarray:
    """The other way round: a place of the atlas on the other map."""
    z = (complex(*place) - complex(*f["move"])) / (f["size"] * np.exp(1j * math.radians(f["turn"])))  # fmt: skip
    return np.array([z.real, z.imag])
