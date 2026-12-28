"""Who is around her? Every way of finding enemies (devtools/foes) watches during a walk and writes down what it saw. Nothing acts on it.

``foes.jsonl``: one row a second while somebody is known: compass way, seconds since last seen, who saw it. ``foes/*.jpg``: at most
60 pictures of moments when a red mark told of an enemy, for a person to look at (they stay on the PC): with 50 looked at and at most
1 in 20 wrong, marks may count (devtools/foes/README.md).
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
MOST, APART_S = 60, 3.0


def finder(game: str = "genshin"):
    f = HERE.parent / "foes" / "foes.py"
    spec = importlib.util.spec_from_file_location("foes_for_watching", f)
    m = importlib.util.module_from_spec(spec)
    import sys

    sys.modules[spec.name] = m
    spec.loader.exec_module(m)
    return m.Foes(game)


class FoeWatch:
    def __init__(self, out: Path, foes=None):
        self.out, self.foes, self.broken = Path(out), foes, ""
        self.rows = self.pictures = self.looks = 0
        self.last_row = self.last_picture = -1e9
        self.ways, self.ms = {}, []
        if foes is None:
            try:
                self.foes = finder()
            except Exception as e:  # watching must never stop a walk
                self.broken = f"{type(e).__name__}: {str(e)[:120]}"

    def look(self, now: float, full, cam: float, health, walking: bool) -> None:
        if self.broken:
            return
        try:
            self._look(now, full, cam, health, walking)
        except Exception as e:
            self.broken = f"{type(e).__name__}: {str(e)[:120]}"

    def _look(self, now, full, cam, health, walking) -> None:
        self.looks += 1
        self.foes.look(now, full, cam, health, walking)
        self.ms.append(sum(self.foes.ms.values()))
        near = self.foes.near(now, hints=True)
        if near and now - self.last_row >= 1.0:
            self.last_row = now
            self.rows += 1
            row = {"t": round(now, 1), "camera": round(cam), "health": health,
                   "foes": [{"way": round(f.way) % 360, "by": {n: round(now - t, 1) for n, t in f.by.items()}, "counts": f.trusted} for f in near]}  # fmt: skip
            for f in near:
                for n in f.by:
                    self.ways[n] = self.ways.get(n, 0) + 1
            with (self.out / "foes.jsonl").open("a", encoding="utf-8") as f:
                f.write(json.dumps(row) + "\n")
        fresh = any(now - f.by.get("mark", -1e9) < 0.05 for f in near)
        if fresh and self.pictures < MOST and now - self.last_picture >= APART_S:
            import cv2

            self.last_picture = now
            self.pictures += 1
            (self.out / "foes").mkdir(exist_ok=True)
            cv2.imwrite(str(self.out / "foes" / f"mark_{int(now * 10):05d}.jpg"), cv2.resize(full, (1280, 720)))  # fmt: skip

    def says(self) -> dict:
        return {"looks": self.looks, "seconds_with_somebody": self.rows, "seen_by": self.ways, "mark_pictures": self.pictures,
                "ms": round(sorted(self.ms)[len(self.ms) // 2]) if self.ms else None} | ({"broken": self.broken} if self.broken else {}) | (
                {"not_ready": self.foes.why_not} if self.foes is not None and getattr(self.foes, "why_not", None) else {})  # fmt: skip
