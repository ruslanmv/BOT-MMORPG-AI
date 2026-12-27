"""Spatial memory for a live explorer: where am I (key pictures), where have I been (coverage), am I going in circles,
and what is kept from one run to the next. Positions are minimap pixels of one frame; nothing needs an AI model.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import register as rg

CELL = 8.0  # minimap pixels: one square of coverage


class Localizer:
    """Key pictures with their places. ``locate`` matches a new picture against the newest key first, then the others
    nearest to the last known place, and only accepts one that agrees; a step back onto known ground is found again."""

    def __init__(
        self, first: rg.Look, at=(0.0, 0.0), most: int = 60, new_key_px: float = 6.0
    ):
        self.keys: list = [(first, np.asarray(at, float))]
        self.most, self.new_key_px = most, new_key_px
        self.pos = np.asarray(at, float)

    def locate(self, seen: rg.Look, keep: bool = True):
        """The new place (and the key it was matched with), or None: lost."""
        order = sorted(
            range(len(self.keys)),
            key=lambda i: (
                i != len(self.keys) - 1,
                np.linalg.norm(self.keys[i][1] - self.pos),
            ),
        )
        for i in order[:8]:
            look, at = self.keys[i]
            p = rg.match(seen, look.xy, look.des)
            if p is not None:
                self.pos = at + p.at
                if (
                    keep
                    and min(np.linalg.norm(self.pos - k[1]) for k in self.keys)
                    > self.new_key_px
                ):
                    self.keys = (self.keys + [(seen, self.pos.copy())])[-self.most :]
                return self.pos.copy()
        return None

    def save(self, path) -> None:
        des = [
            k[0].des if k[0].des is not None else np.zeros((0, 128), np.float32)
            for k in self.keys
        ]
        ends = np.cumsum([len(d) for d in des])
        np.savez(path, xy=np.concatenate([k[0].xy[: len(d)] for k, d in zip(self.keys, des)]), des=np.concatenate(des),
                 at=np.array([k[1] for k in self.keys]), ends=ends)  # fmt: skip

    @classmethod
    def load(cls, path) -> "Localizer":
        with np.load(path, allow_pickle=False) as z:
            a, keys = 0, []
            for at, b in zip(z["at"], z["ends"]):
                keys.append(
                    (rg.Look(z["xy"][a:b], z["des"][a:b] if b > a else None), at)
                )
                a = b
        loc = cls(keys[0][0], keys[0][1])
        loc.keys = keys
        return loc


class Coverage:
    """Squares of the map the character walked through (the line between two places counts, not only its ends)."""

    def __init__(self, cell: float = CELL):
        self.cell, self.cells, self.visits = cell, set(), 0

    def _cells(self, a, b):
        a, b = np.asarray(a, float), np.asarray(b, float)
        n = max(1, int(np.linalg.norm(b - a) / (self.cell / 2)))
        return {tuple((a + (b - a) * k / n) // self.cell) for k in range(n + 1)}

    def walk(self, a, b) -> int:
        """Add one move; returns how many squares were new."""
        cs = self._cells(a, b)
        new = cs - self.cells
        self.visits += len(cs)
        self.cells |= new
        return len(new)

    def area_px2(self) -> float:
        return len(self.cells) * self.cell**2


class Loops:
    """Going in circles: no new square in the last ``window`` steps although the character keeps moving."""

    def __init__(self, window: int = 8):
        self.window, self.new = window, []

    def add(self, new_cells: int) -> bool:
        self.new.append(new_cells)
        return len(self.new) >= self.window and sum(self.new[-self.window :]) == 0


def summary(visited, cov: Coverage, minutes: float, recoveries: list, ms: list) -> dict:
    pts = np.asarray(visited, float)
    walked = (
        float(np.sum(np.linalg.norm(np.diff(pts, axis=0), axis=1)))
        if len(pts) > 1
        else 0.0
    )
    return {
        "walked_px": round(walked, 1),
        "farthest_px": round(float(np.max(np.linalg.norm(pts - pts[0], axis=1))), 1)
        if len(pts)
        else 0.0,
        "new_squares": len(cov.cells),
        "squares_per_minute": round(len(cov.cells) / max(minutes, 1e-6), 1),
        "repeat_share": round(1 - len(cov.cells) / max(cov.visits, 1), 3),
        "recoveries": len(recoveries),
        "recoveries_located_again": sum(1 for r in recoveries if r),
        "ms_per_step_own_work": round(float(np.median(ms)), 1) if ms else None,
        "minutes": round(minutes, 2),
    }


def save_state(path: Path, visited, walls) -> None:
    Path(path).write_text(json.dumps({"visited": [list(map(float, v)) for v in visited], "walls": [[list(map(float, p)), w] for p, w in walls]}))  # fmt: skip


def load_state(path: Path):
    d = json.loads(Path(path).read_text())
    return [np.array(v) for v in d["visited"]], [
        (np.array(p), w) for p, w in d["walls"]
    ]


assert math.isfinite(CELL)
