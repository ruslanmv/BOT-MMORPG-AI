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
        self, first: rg.Look, at=(0.0, 0.0), most: int = 300, new_key_px: float = 6.0
    ):
        self.keys: list = [(first, np.asarray(at, float))]
        self.most, self.new_key_px = most, new_key_px
        self.pos = np.asarray(at, float)

    faint = False  # look for marks that hardly stand out too

    def look(self, crop) -> rg.Look:
        return rg.look(crop, faint=self.faint)

    def locate(self, seen: rg.Look, keep: bool = True, wide: bool = False, near: float = 0.0, reach: float = math.inf):  # fmt: skip
        """The new place, or None: lost. ``wide``: try every key picture, for the start of a run, which can be anywhere on the
        known map (2026-12-27: only the 8 nearest to the end of the last run were tried, so known ground was "a new frame").
        ``reach``: how far (pixels) the player can have come since the last sure place; a match farther away is a place that looks alike."""
        order = sorted(
            range(len(self.keys)),
            key=lambda i: (
                i != len(self.keys) - 1,
                np.linalg.norm(self.keys[i][1] - self.pos),
            ),
        )
        for i in order if wide else order[:8]:
            look, at = self.keys[i]
            p = rg.match(seen, look.xy, look.des)
            if p is not None and np.linalg.norm(at + p.at - self.pos) <= reach:
                self.pos = at + p.at
                if keep and min(np.linalg.norm(self.pos - k[1]) for k in self.keys) > self.new_key_px:  # fmt: skip
                    self._keep(seen, self.pos.copy())
                return self.pos.copy()
        at = self._close_by(seen, near) if near else None
        if at is not None:
            self.pos = at
            return at.copy()
        return None

    def _close_by(self, seen: rg.Look, near: float, need: int = 9):
        """Less proof is enough within ``near`` pixels of the last sure place. (2026-12-27: in 11 of 12 lost runs the right place
        was found, with 7-13 agreeing marks where 14 are asked for.) The marks are counted over the nearest key pictures together,
        and two of them must agree (one, while there is only one): what stands still on the screen (the ring, the view cone) fits one key picture at a time and
        once pulled the place 8 pixels off. Never for the start of a run, which can be anywhere."""
        if seen.des is None:
            return None
        votes, marks, whose = [], [], []
        for n, (look, at) in enumerate(sorted(self.keys, key=lambda k: np.linalg.norm(k[1] - self.pos))[:8]):  # fmt: skip
            v, q = rg.shifts(seen, look)
            ok = (np.linalg.norm(v, axis=1) > 1) & (np.linalg.norm(v + at - self.pos, axis=1) <= near)  # fmt: skip
            votes.append(v[ok] + at)
            marks.append(q[ok])
            whose.append(np.full(int(ok.sum()), n))
        v, q, whose = (np.concatenate(x) for x in (votes, marks, whose))
        if len(v) < need:
            return None
        close = np.linalg.norm(v[:, None] - v[None], axis=2) < rg.Rules().near
        mine = close[max(range(len(v)), key=lambda i: len(set(q[close[i]])))]
        ids = sorted(set(q[mine]))
        if len(ids) < need or sum(np.bincount(whose[mine]) >= 3) < min(
            2, len(self.keys)
        ):
            return None
        if np.linalg.norm(seen.xy[ids].std(0)) < rg.Rules().spread:
            return None
        return v[mine].mean(0)

    def _keep(self, seen: rg.Look, at) -> None:
        """Add a key picture. When there are too many, the most crowded one goes, never the first or the newest: a long walk
        stays known from its start (2026-12-27: only the newest 60 were kept, about 360 pixels of walking)."""
        self.keys.append((seen, np.asarray(at, float)))
        if len(self.keys) > self.most:
            p = np.array([k[1] for k in self.keys])
            d = np.sort(np.linalg.norm(p[:, None] - p[None], axis=2), axis=1)[:, 1:3].sum(1)  # fmt: skip
            del self.keys[1 + int(np.argmin(d[1:-1]))]

    def save(self, path) -> None:
        des = [
            k[0].des if k[0].des is not None else np.zeros((0, 128), np.float32)
            for k in self.keys
        ]
        ends = np.cumsum([len(d) for d in des])
        np.savez(path, xy=np.concatenate([k[0].xy[: len(d)] for k, d in zip(self.keys, des)]), des=np.concatenate(des).astype(np.uint8),  # whole numbers 0-255: exact, a quarter of the size
                 at=np.array([k[1] for k in self.keys]), ends=ends)  # fmt: skip

    @classmethod
    def load(cls, path) -> "Localizer":
        with np.load(path, allow_pickle=False) as z:
            a, keys = 0, []
            for at, b in zip(z["at"], z["ends"]):
                keys.append(
                    (
                        rg.Look(
                            z["xy"][a:b],
                            z["des"][a:b].astype(np.float32) if b > a else None,
                        ),
                        at,
                    )  # fmt: skip
                )
                a = b
        loc = cls(keys[0][0], keys[0][1])
        loc.keys = keys
        return loc


class Compass:
    """Is the camera reading right? Every sure step tells: the keys should have led one way, the minimap shows the way really
    walked. When the last steps agree on the same difference, the reading is corrected by it; when they do not, it is left alone.
    (2026-12-27: with a reading 90 degrees off the explorer walks as much as ever but stays close to its start.)"""

    def __init__(
        self, last: int = 5, need: int = 3, agree: float = 0.9, small: float = 12.0
    ):
        self.last, self.need, self.agree, self.small = last, need, agree, small
        self.off: list = []

    def add(self, key_way: float, camera: float, went: float) -> None:
        """``key_way``: the way of the keys, from straight ahead. ``camera``: as read, without the correction."""
        self.off = (self.off + [math.radians(went - key_way - camera)])[-self.last :]

    def fix(self) -> int:
        """Degrees to add to the camera reading; 0 when it is right or the steps do not agree."""
        if len(self.off) < self.need:
            return 0
        x, y = np.mean(np.cos(self.off)), np.mean(np.sin(self.off))
        d = math.degrees(math.atan2(y, x))
        return round(d) if math.hypot(x, y) >= self.agree and abs(d) > self.small else 0


class View:
    """Where the camera looks, followed over time. A single reading can be the opposite of the truth for seconds: in the first live run
    with a turning camera (2026-12-27) it said south-east while the character walked west, and jumped 120-180 degrees without a turn.
    So a jump is not believed at once: the brightest direction near the expected one counts, until the way really walked or
    many looks in a row say otherwise. And what did not move although the camera turned is a bright patch of ground, not the cone
    (found by the second session's made-up cases: with turns of 45 degrees one after another the reading stayed on such a patch)."""

    NEAR, FAR, LOOKS = 50.0, 70.0, 25  # degrees, degrees, looks

    def __init__(self):
        self.cam, self.scores = None, None
        self.jumps, self.other, self.against = 0, [], []
        self.raw, self.asked, self.ground = None, 0.0, None

    def turned(self, degrees: float) -> None:
        if self.cam is not None:
            self.cam = (self.cam + degrees) % 360
        self.other = [(o + degrees) % 360 for o in self.other]
        self.asked += degrees

    def forget(self) -> None:
        """The camera may have moved by itself or by hand (a fight, a menu)."""
        self.cam, self.other, self.against = None, [], []
        self.raw, self.asked, self.ground = None, 0.0, None

    def see(self, scores) -> int:
        """``scores``: explore_live.heading_scores of the newest picture. Returns the direction to use."""
        self.scores = np.asarray(scores, float)
        at = np.arange(len(self.scores)) * 360.0 / len(self.scores)
        raw = float(at[int(np.argmax(self.scores))])
        if self.raw is not None and abs(_apart(self.asked, 0)) >= 25:
            self.ground = raw if abs(_apart(raw, self.raw)) <= 12 else None
        self.raw, self.asked = raw, 0.0
        ground = (
            self.cam is not None
            and self.ground is not None
            and abs(_apart(raw, self.ground)) <= 15
            and abs(_apart(raw, self.cam)) > 20
        )
        if self.cam is None or (not ground and abs(_apart(raw, self.cam)) <= self.NEAR):
            self.cam, self.other = raw, []
            return round(raw)
        self.jumps += 1
        self.other = [o for o in self.other if abs(_apart(o, raw)) <= 30][
            -self.LOOKS :
        ] + [raw]
        if len(self.other) >= self.LOOKS:
            self.cam, self.other, self.ground = raw, [], None
            return round(raw)
        if ground:
            return round(self.cam) % 360  # the ordered turns are known well
        near = np.abs([_apart(a, self.cam) for a in at]) <= self.NEAR / 2
        if self.scores[near].max() > 0.3 * self.scores.max():
            self.cam = float(at[near][int(np.argmax(self.scores[near]))])
        return round(self.cam) % 360

    def walked(self, key_way: float, went: float) -> bool:
        """A straight piece really led to ``went``. True when the direction used was wrong and has been put right."""
        if self.cam is None or self.scores is None:
            return False
        real = (went - key_way) % 360
        if abs(_apart(real, self.cam)) < self.FAR:
            self.against = []
            return False
        self.against = [a for a in self.against if abs(_apart(a, real)) <= 45] + [real]
        at = np.arange(len(self.scores)) * 360.0 / len(self.scores)
        near = np.abs([_apart(a, real) for a in at]) <= 40
        # one piece is enough when the cone can be seen there too; without a cone it is a wrong calibration (Compass)
        if self.scores[near].max() <= 0.4 * self.scores.max():
            return False
        self.cam = float(at[near][int(np.argmax(self.scores[near]))])
        self.other, self.against = [], []
        return True


def _apart(a: float, b: float) -> float:
    return (a - b + 180) % 360 - 180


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


def areas(mem: Path) -> list:
    """Every saved map that belongs to ``mem``: mem.npz, mem-2.npz, ... (one per separate piece of ground)."""
    mem = Path(mem)
    more = [p for p in mem.parent.glob(mem.name + "-*.npz") if p.stem[len(mem.name) + 1 :].isdigit()]  # fmt: skip
    first = [mem.with_name(mem.name + ".npz")]
    return [p for p in first if p.exists()] + sorted(more, key=lambda p: int(p.stem.rsplit("-", 1)[1]))  # fmt: skip


def new_area(mem: Path) -> Path:
    """A name that is still free, without a suffix: a place that is not recognised never overwrites an old map."""
    mem, n = Path(mem), 1
    while mem.with_name(mem.name + ("" if n == 1 else f"-{n}") + ".npz").exists():
        n += 1
    return mem.with_name(mem.name + ("" if n == 1 else f"-{n}"))


def load_starts(path: Path) -> list:
    """Where in ``visited`` each run starts. Files from before 2026-12-27 have none: one run."""
    return json.loads(Path(path).read_text()).get("starts") or [0]


def save_state(path: Path, visited, walls, starts=(0,), bumps=()) -> None:
    Path(path).write_text(json.dumps({"starts": list(starts), "visited": [list(map(float, v)) for v in visited], "walls": [[list(map(float, p)), w] for p, w in walls], "bumps": sorted(bumps)}))  # fmt: skip


def load_state(path: Path):
    d = json.loads(Path(path).read_text())
    return [np.array(v) for v in d["visited"]], [
        (np.array(p), w) for p, w in d["walls"]
    ]


def load_bumps(path: Path) -> set:
    """Which of the walls were only walked against or climbed; maps from before 2026-12-28 do not say, so none."""
    return set(json.loads(Path(path).read_text()).get("bumps", ()))


assert math.isfinite(CELL)


class Trails:
    """Routes along the character's own earlier trails: every place it walked between is known to be walkable. Used to
    leave a place boxed in by rock or water (2026-12-27: 25 climbs in a hilltop camp, 3 new squares in 6 minutes)."""

    def __init__(
        self, visited, step: float = 6.0, join: float = 5.0, gap: float = 20.0
    ):
        pts, keep = [np.asarray(p, float) for p in visited], []
        for p in pts:  # thin out, keeping the order of walking
            if not keep or np.linalg.norm(p - keep[-1][0]) >= step:
                keep.append((p, len(keep)))
        self.pts = np.array([p for p, _ in keep]) if keep else np.zeros((0, 2))
        n = len(self.pts)
        self.nbr = {i: [] for i in range(n)}
        for i in range(n - 1):
            d = float(np.linalg.norm(self.pts[i] - self.pts[i + 1]))
            if d < gap:  # consecutive and close: walked from one to the next
                self.nbr[i].append((i + 1, d))
                self.nbr[i + 1].append((i, d))
        for i in range(n):  # the same place on two trails
            d = np.linalg.norm(self.pts - self.pts[i], axis=1)
            for j in np.flatnonzero((d < join) & (np.arange(n) > i + 1)):
                self.nbr[i].append((int(j), float(d[j])))
                self.nbr[int(j)].append((i, float(d[j])))

    def route(self, start, goal_score, blocked=(), wide: float = 9.0, per_px: float = 0.0) -> list:  # fmt: skip
        """Points from the nearest trail point to the best goal (``goal_score(point)`` > 0), as map pixels; [] if none. Never
        over a place in ``blocked``: an old trail that led down a cliff cannot be walked back. ``per_px``: what a pixel of
        walking costs, so that the nearest fork with something untried wins over a far place with a little more."""
        from heapq import heappop, heappush

        if not len(self.pts):
            return []
        s = int(np.argmin(np.linalg.norm(self.pts - np.asarray(start, float), axis=1)))
        dist, back, heap = {s: 0.0}, {s: None}, [(0.0, s)]
        while heap:
            d, i = heappop(heap)
            if d > dist[i]:
                continue
            for j, w in self.nbr[i]:
                if any(np.linalg.norm(self.pts[j] - b) < wide for b in blocked):
                    continue
                if d + w < dist.get(j, math.inf):
                    dist[j], back[j] = d + w, i
                    heappush(heap, (d + w, j))
        best = max(dist, key=lambda i: goal_score(self.pts[i]) - per_px * dist[i] if dist[i] > 30 else -math.inf)  # fmt: skip
        if goal_score(self.pts[best]) <= 0 or dist[best] <= 30:
            return []
        path = [best]
        while back[path[-1]] is not None:
            path.append(back[path[-1]])
        return [self.pts[i] for i in reversed(path)]


def edge_score(cov: Coverage, radius: int = 3):
    """How much unknown ground lies around a place: unknown squares within ``radius`` squares (higher is better)."""

    def score(p):
        cx, cy = (np.asarray(p, float) // cov.cell).astype(int)
        return sum(
            (cx + dx, cy + dy) not in cov.cells
            for dx in range(-radius, radius + 1)
            for dy in range(-radius, radius + 1)
        )

    return score


class Corner:
    """Caught in a corner: three bumps or climbs at one place within 20 seconds. Then she leaves along her own trail instead of
    trying one way after the other (made-up worlds, 2026-12-28: up to 45 s at one rock, the way she had come was open)."""

    TIMES, WITHIN_S, NEAR_PX = 3, 20.0, 10.0

    def __init__(self):
        self.hits = []

    def hit(self, now: float, pos) -> None:
        self.hits = [h for h in self.hits if now - h[0] < self.WITHIN_S] + [(now, np.array(pos, float))]  # fmt: skip

    def caught(self, now: float, pos) -> bool:
        return sum(now - t < self.WITHIN_S and np.linalg.norm(p - pos) < self.NEAR_PX for t, p in self.hits) >= self.TIMES  # fmt: skip


class WayOut:
    """Follows one route out of a boxed-in place, point by point, and gives it up when it does not get on."""

    LATE_S, AGAIN_S, NEAR_PX = 15.0, 30.0, 10.0

    def __init__(self):
        self.points, self.failed = [], []
        self.since, self.last_try, self.taken, self.arrived = 0.0, -math.inf, 0, 0

    @property
    def active(self) -> bool:
        return bool(self.points)

    def begin(self, now: float, pos, visited, cov, score=None, per_px: float = 0.0) -> bool:  # fmt: skip
        if self.active or now - self.last_try <= self.AGAIN_S:
            return self.active
        self.last_try = self.since = now
        self.points = Trails(visited).route(pos, score or edge_score(cov), self.failed, per_px=per_px)  # fmt: skip
        self.taken += self.active
        return self.active

    def target(self, now: float, pos):
        """The point to walk to now, or None: arrived, or given up because no point was reached for a while."""
        pos = np.asarray(pos, float)
        # she walks to the third point ahead, so she may cut the corner of the first two: whichever is reached, those before it
        # are done too (found by the Studio session, 2026-12-28; before, she waited at the third point until the way was given up)
        while near := [i for i, p in enumerate(self.points[:3]) if np.linalg.norm(p - pos) < self.NEAR_PX]:  # fmt: skip
            del self.points[: near[-1] + 1]
            self.since = now
            self.arrived += not self.points
        if not self.points:
            return None
        if now - self.since > self.LATE_S:
            self.failed.append(self.points[0])
            self.points, self.last_try = [], now
            return None
        return self.points[min(2, len(self.points) - 1)]
