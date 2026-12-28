"""Does she remember which path led nowhere? A practice world with a fork, run with the real explorer. See FORK_MEMORY.md.

From the start a path leads to a fork. One branch is a road and ends at a cliff; the other has no road and leads to open ground.
The cliffs are not on the minimap, as in the game. Visit 1 starts with an empty memory, visit 2 at the same start with the map
visit 1 saved. Only this scorer knows the truth. The first turn into the dead end is fair; going there again is not.
"""

import argparse
import json
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pretend  # noqa: E402

VISITS_S = (
    240,
    150,
)  # pretend seconds; the straight way to the open ground takes about 55
INTO = 25  # pixels into the dead end before it counts as gone there


class Fork(pretend.World):
    def __init__(self, seed: int):
        super().__init__(seed, rocks=0, lakes=0)
        r = np.random.default_rng(9000 + seed)
        size, c = pretend.SIZE, pretend.SIZE / 2
        im = np.full((size, size, 3), (30, 112, 100), np.uint8)
        for _ in range(5000):
            x, y, k = *r.integers(0, size, 2), int(r.integers(-22, 22))
            cv2.circle(im, (int(x), int(y)), int(r.integers(1, 5)), tuple(int(np.clip(v + k, 0, 255)) for v in (30, 112, 100)), -1)  # fmt: skip
        stem, dead, good = r.integers(36, 50), r.integers(55, 75), r.integers(55, 75)
        wide = int(r.integers(22, 30))
        # 8 versions of the same fork: turned by quarters, and mirrored
        a, flip = np.radians(90 * (seed % 4)), -1 if seed // 4 % 2 else 1
        turn = np.array([[np.cos(a), -np.sin(a)], [np.sin(a), np.cos(a)]])
        at = lambda x, y: turn @ np.array([flip * x, y], float) + c  # noqa: E731
        fork, end = at(0, -stem), at(-dead, -stem - 20)
        mouth, self.open = at(good, -stem - 20), at(good + 55, -stem - 40)
        px = lambda p: tuple(int(v) for v in np.round(p))  # noqa: E731
        self.ground = np.zeros((size, size), np.uint8)
        for p, q in ((at(0, 0), fork), (fork, end), (fork, mouth), (mouth, self.open)):
            cv2.line(self.ground, px(p), px(q), 1, wide)
        cv2.circle(self.ground, px(self.open), 60, 1, -1)
        cv2.polylines(im, [np.array([px(at(0, 0)), px(fork), px(end)])], False, (110, 160, 160), 5)  # fmt: skip
        self.im, self.fork, self.end = im, fork, end
        self.dead_s = self.entries = 0
        self.open_at, self.inside, self.path = None, False, []

    def free(self, p) -> bool:
        return bool(self.ground[tuple(np.round(p).astype(int)[::-1])])

    def walk(self, way, dt):
        super().walk(way, dt)
        along = (self.end - self.fork) / np.linalg.norm(self.end - self.fork)
        deep = float((self.pos - self.fork) @ along)
        self.dead_s += dt * (deep > INTO)
        if deep > INTO and not self.inside:
            self.entries += 1
            self.inside = True
        elif deep < INTO / 2:
            self.inside = False
        if self.open_at is None and np.hypot(*(self.pos - self.open)) < 55:
            self.open_at = self._t
        self.path.append(self.pos.copy())


def run(seed: int, pictures=None, visits=VISITS_S, **more) -> list:
    rows = []
    with tempfile.TemporaryDirectory() as d:
        mem = Path(d) / "memory" / "main"
        for n, seconds in enumerate(visits, 1):
            w = Fork(seed)
            w.r = np.random.default_rng(100 * seed + n)
            s = pretend.run_walking(w, Path(d) / str(n), seconds, memory=mem, look_s=0.3, **more)  # fmt: skip
            rows.append(
                {
                    "seed": seed,
                    "visit": n,
                    "dead_end_entries": w.entries,
                    "dead_end_s": round(w.dead_s, 1),
                    "open_after_s": w.open_at and round(w.open_at, 1),
                    "stop": s["stopped"],
                    "found": s.get("dead_ends"),
                    "sides": s.get("side_ways"),
                    "routes": s["routes_out"],
                    "memory": str(s.get("memory", s.get("known", "")))[:60],
                }
            )
            if pictures:
                im = w.im.copy()
                im[w.ground == 0] //= 3
                for p, q in zip(w.path[::3], w.path[3::3]):
                    cv2.line(im, tuple(map(int, p)), tuple(map(int, q)), (60, 60, 255), 1)  # fmt: skip
                cv2.imwrite(str(Path(pictures) / f"fork-{seed}-{n}.png"), cv2.resize(im[540:860, 540:860], None, fx=2, fy=2))  # fmt: skip
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", type=int, nargs="+", default=range(1, 9))
    ap.add_argument("--pictures")
    ap.add_argument("--first-only", action="store_true")
    ap.add_argument("--dead-ends", action="store_true", help="with dead_ends.py")
    a = ap.parse_args()
    if a.dead_ends:
        import drive_explore

        drive_explore.DEAD_ENDS = True
    for seed in a.seeds:
        for row in run(seed, a.pictures, VISITS_S[: 1 if a.first_only else 2]):
            print(json.dumps(row), flush=True)
