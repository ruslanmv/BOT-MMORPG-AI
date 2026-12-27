"""A made-up outdoor area with a known truth: terrain, roads, a bridge, two places that look alike, a one-way drop.

It draws what a player would see: a round minimap (upper left) and a small scene picture. Distances are in metres. One
metre is ``SCALE`` pixels on the minimap. Everything follows from the area number, so a run can be repeated exactly.
"""

from __future__ import annotations

import math

import cv2
import numpy as np
from recording import Frame

SCALE = 1.5  # minimap pixels per metre
CROP, RING = 192, 90  # crop size and the radius of the ring, in pixels
STEP = 170.0  # metres between crossings
HZ = 5.0
WALK, RUN = 5.0, 7.5  # metres per second
P, Q = (1, 1), (3, 2)  # the two crossings that look alike


def _noise(rng, size, octaves, power=0.55):
    out = np.zeros((size, size), np.float32)
    for k, cells in enumerate(octaves):
        g = rng.random((cells + 1, cells + 1), dtype=np.float32)
        out += cv2.resize(g, (size, size), interpolation=cv2.INTER_CUBIC) * power**k
    return (out - out.min()) / (np.ptp(out) + 1e-6)


class Area:
    """Roads: ``edges[(a, b)]`` is a line of points from crossing a to crossing b. ``one_way`` holds the drops (a -> b)."""

    def __init__(self, seed: int):
        self.seed = seed
        rng = self.rng = np.random.default_rng(seed)
        cols, rows = 5, 4
        jitter = {
            (i, j): rng.uniform(-22, 22, 2) for i in range(cols) for j in range(rows)
        }
        around = [(-1, 0), (1, 0), (0, -1), (0, 1)]
        for d in [(0, 0), *around]:  # the double: same place, same roads around it
            jitter[(Q[0] + d[0], Q[1] + d[1])] = jitter[(P[0] + d[0], P[1] + d[1])]
        self.nodes = {k: np.array([130 + k[0] * STEP, 130 + k[1] * STEP]) + v for k, v in jitter.items()}  # fmt: skip
        self.size = int(260 + STEP * (cols - 1))
        self.edges, bend = {}, {}
        for i, j in self.nodes:
            for d in ((1, 0), (0, 1)):
                k = (i + d[0], j + d[1])
                if k in self.nodes:
                    bend[((i, j), k)] = rng.uniform(-26, 26)
        for d in around:

            def key(c, d=d):
                a, b = c, (c[0] + d[0], c[1] + d[1])
                return (a, b) if a < b else (b, a)

            bend[key(Q)] = bend[key(P)]
        near = {
            k for k in bend if P in k or Q in k
        }  # never take these away: they make the double
        spare = [k for k in bend if k not in near]
        rng.shuffle(spare)
        gone = {tuple(map(tuple, k)) for k in spare[:5]}
        for (a, b), v in bend.items():
            if (a, b) in gone:
                continue
            self.edges[(a, b)] = self._curve(self.nodes[a], self.nodes[b], v)
        # the bridge: two roads cross over each other in the middle of a cell and do not meet
        self.cell = (0, 2)
        i, j = self.cell
        self.upper, self.lower = (
            ((i, j), (i + 1, j + 1)),
            ((i, j + 1), (i + 1, j)),
        )
        for e in (self.upper, self.lower):
            self.edges[e] = self._curve(self.nodes[e[0]], self.nodes[e[1]], 0)
        self.crossing = _meet(self.edges[self.upper], self.edges[self.lower])
        self._connect()
        flat = [e for e in self.edges if e not in (self.upper, self.lower) and P not in e and Q not in e]  # fmt: skip
        first = int(rng.integers(len(flat)))
        # a drop: only from a to b, and never on a road that is the only way back (2026-12-27: area 123 could not be surveyed)
        self.one_way = {
            next(e for e in flat[first:] + flat[:first] if self._way_back(e))
        }
        self._draw(rng)
        n = 26
        self.marks = [(rng.uniform(0, self.size, 2), rng.uniform(18, 60), rng.uniform(4, 14),
                       rng.integers(20, 235, 3), int(rng.integers(3))) for _ in range(n)]  # fmt: skip
        self.hills = [rng.uniform(0, math.tau, 6), rng.uniform(1, 5, 6)]

    def _way_back(self, drop) -> bool:
        """Is there a way from the foot of the drop to its top that does not climb the drop?"""
        seen, todo = {drop[1]}, [drop[1]]
        while todo:
            x = todo.pop()
            for e in self.edges:
                if (
                    e != drop
                    and x in e
                    and (y := e[1] if x == e[0] else e[0]) not in seen
                ):
                    seen.add(y)
                    todo.append(y)
        return drop[0] in seen

    def _connect(self):
        """Put roads back until every crossing can be reached."""
        while True:
            seen, todo = {(0, 0)}, [(0, 0)]
            while todo:
                x = todo.pop()
                for a, b in self.edges:
                    for y in {a, b} if x in (a, b) else ():
                        if y not in seen:
                            seen.add(y)
                            todo.append(y)
            miss = [n for n in self.nodes if n not in seen]
            if not miss:
                return
            for m in miss:
                for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    k = (m[0] + d[0], m[1] + d[1])
                    if k in seen:
                        e = (m, k) if m < k else (k, m)
                        self.edges[e] = self._curve(
                            self.nodes[e[0]], self.nodes[e[1]], 8
                        )
                        break
                else:
                    continue
                break

    @staticmethod
    def _curve(a, b, bend):
        t = np.linspace(0, 1, max(2, int(np.linalg.norm(b - a) / 2)))[:, None]
        d = b - a
        n = np.array([-d[1], d[0]]) / np.linalg.norm(d)
        return a + d * t + n * np.sin(t * math.pi) * bend

    def _draw(self, rng):
        s = int(self.size * SCALE)
        shape = _noise(rng, s, (7, 15, 34, 80))
        rock = _noise(rng, s, (60, 130, 300), 0.8)
        water = _noise(rng, s, (5, 9))
        for a in (shape, rock, water):  # copy the ground around P to Q
            p, q = (self.nodes[c] * SCALE for c in (P, Q))
            r = int(108 * SCALE)
            px, py, qx, qy = (int(round(v)) for v in (*p, *q))
            yy, xx = np.mgrid[-r : r + 1, -r : r + 1]
            w = np.clip((r - np.hypot(xx, yy)) / (14 * SCALE), 0, 1).astype(np.float32)
            src = a[py - r : py + r + 1, px - r : px + r + 1].copy()
            dst = a[qy - r : qy + r + 1, qx - r : qx + r + 1]
            dst[:] = dst * (1 - w) + src * w
        img = np.empty((s, s, 3), np.float32)
        img[:] = (74, 118, 96)
        img[shape > 0.62] = (96, 124, 134)
        img[shape > 0.78] = (142, 150, 158)
        img[(water < 0.26)] = (150, 116, 62)
        lines = np.abs((shape * 14) % 1 - 0.5) < 0.05  # height lines
        img[lines] *= 0.72
        img *= (0.78 + 0.44 * rock)[..., None]
        for e, line in sorted(
            self.edges.items(), key=lambda kv: kv[0] == getattr(self, "upper", None)
        ):
            pts = (line * SCALE).round().astype(np.int32).reshape(-1, 1, 2)
            cv2.polylines(img, [pts], False, (70, 86, 96), 9, cv2.LINE_AA)
            cv2.polylines(img, [pts], False, (150, 186, 204), 5, cv2.LINE_AA)
        self.ground = np.clip(img, 0, 255).astype(np.uint8)

    # -- the truth about levels ---------------------------------------------------------------------------------
    def level_of(self, edge) -> str:
        return "upper" if edge == self.upper else "lower"

    def near_bridge(self, pos, r=30.0) -> bool:
        return float(np.linalg.norm(np.asarray(pos) - self.crossing)) < r

    # -- pictures -----------------------------------------------------------------------------------------------
    def minimap(self, pos, yaw, rng, *, turning=False, hidden=False, enemies=(), text=False, zoom=1.0):  # fmt: skip
        """The crop around the minimap ring. ``turning``: the map turns with the camera and the arrow points up."""
        c = CROP / 2
        if hidden:  # an effect covers it
            g = cv2.resize(rng.integers(90, 255, (6, 6, 3), np.uint8), (CROP, CROP), interpolation=cv2.INTER_CUBIC)  # fmt: skip
            return g
        ang = math.degrees(yaw) + 90 if turning else 0.0
        m = cv2.getRotationMatrix2D((c, c), ang, zoom)
        m[:, 2] += m[:, :2] @ (np.array([c, c]) - np.asarray(pos) * SCALE)
        # (rotation about the player: first move the player to the middle, then turn)
        g = cv2.warpAffine(self.ground, _about(pos, ang, zoom), (CROP, CROP), flags=cv2.INTER_LINEAR, borderValue=(60, 60, 60))  # fmt: skip
        g = np.clip(g * rng.uniform(0.93, 1.07) + rng.normal(0, 3, g.shape), 0, 255).astype(np.uint8)  # fmt: skip
        out = np.full_like(g, 0)
        out[:] = cv2.resize(rng.integers(60, 190, (4, 4, 3), np.uint8), (CROP, CROP))
        disc = np.zeros((CROP, CROP), np.uint8)
        cv2.circle(disc, (int(c), int(c)), RING, 255, -1)
        out[disc > 0] = g[disc > 0]
        cv2.circle(out, (int(c), int(c)), RING, (236, 240, 242), 3, cv2.LINE_AA)
        for e in enemies:
            q = (np.asarray(e) - pos) * SCALE
            if turning:
                a = math.radians(-ang)
                q = np.array([q[0] * math.cos(a) - q[1] * math.sin(a), q[0] * math.sin(a) + q[1] * math.cos(a)])  # fmt: skip
            if np.hypot(*q) < RING - 8:
                cv2.circle(
                    out,
                    (int(c + q[0]), int(c + q[1])),
                    4,
                    (30, 30, 235),
                    -1,
                    cv2.LINE_AA,
                )
        a = -math.pi / 2 if turning else yaw
        tip = [(c + r * math.cos(a + d), c + r * math.sin(a + d)) for r, d in ((9, 0), (8, 2.5), (8, -2.5))]  # fmt: skip
        cv2.fillPoly(out, [np.array(tip, np.int32)], (250, 200, 40), cv2.LINE_AA)
        if text:
            cv2.putText(out, str(int(rng.integers(200, 9999))), (int(rng.integers(20, 90)), int(rng.integers(50, 150))),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, (40, 210, 250), 2, cv2.LINE_AA)  # fmt: skip
        return out

    def scene(self, pos, yaw, level, rng, *, mist=False):
        """A small picture ahead: hills, landmarks, and near the bridge the railing (on it) or the arch (under it)."""
        w, h, fov = 160, 90, math.radians(90)
        im = np.zeros((h, w, 3), np.float32)
        im[:46] = (226, 196, 150)
        im[46:] = (70, 120, 90)
        bear = yaw + (np.arange(w) / w - 0.5) * fov
        ridge = 46 - 9 - 7 * sum(np.sin(bear * round(k) + p) for p, k in zip(*self.hills)) / 6  # fmt: skip
        for x in range(w):
            im[int(ridge[x]) : 46, x] = (120, 128, 104)
        todo = []
        for at, high, wide, color, kind in self.marks:
            d = at - pos
            dist = float(np.hypot(*d))
            off = (math.atan2(d[1], d[0]) - yaw + math.pi) % math.tau - math.pi
            if 6 < dist < 330 and abs(off) < fov * 0.62:
                todo.append((dist, off, high, wide, color, kind))
        for dist, off, high, wide, color, kind in sorted(todo, key=lambda x: -x[0]):
            x, k = w * (0.5 + off / fov), 90 / dist
            hw, hh = max(1.0, wide * k), max(2.0, high * k)
            fade = min(1.0, 90 / dist)
            col = tuple(float(v) for v in np.array(color) * fade + 170.0 * (1 - fade))
            if kind == 0:
                cv2.rectangle(im, (int(x - hw), int(48 - hh)), (int(x + hw), 48), col, -1)  # fmt: skip
            elif kind == 1:
                cv2.fillPoly(im, [np.array([[x - hw, 48], [x + hw, 48], [x, 48 - hh]], np.int32)], col)  # fmt: skip
            else:
                cv2.circle(im, (int(x), int(48 - hh / 2)), int(max(2, hh / 2)), col, -1)
        if self.near_bridge(pos):
            if level == "upper":
                cv2.rectangle(im, (0, 58), (w, 63), (60, 84, 112), -1)
                for x in range(int(-yaw * 60) % 16, w, 16):
                    cv2.rectangle(im, (x, 58), (x + 3, 80), (50, 70, 96), -1)
            else:
                cv2.rectangle(im, (0, 0), (w, 20), (52, 58, 66), -1)
                for x in range(int(-yaw * 60) % 54, w, 54):
                    cv2.rectangle(im, (x, 0), (x + 13, 72), (62, 70, 80), -1)
        if mist:
            im = im * 0.03 + np.array([205, 203, 200]) * 0.97
        im = im * rng.uniform(0.94, 1.06) + rng.normal(0, 4, im.shape)
        return np.clip(im, 0, 255).astype(np.uint8)

    def full(self, pos, yaw, level, rng, size=(1280, 720), *, hp=0.7, menu=False, at=(24, 18), scale=1.0, **kw):  # fmt: skip
        """A whole game picture, for the calibration tests: scene behind, minimap upper left, health bar below."""
        w, h = size
        im = cv2.resize(self.scene(pos, yaw, level, rng), (w, h))
        if menu:
            im[:] = (52, 44, 40)
            cv2.putText(im, "PRIVATE MENU", (w // 3, h // 2), 0, 2, (240, 240, 240), 3)
            return im
        m = self.minimap(pos, yaw, rng, **kw)
        n = int(CROP * scale)
        m = cv2.resize(m, (n, n), interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_LINEAR)  # fmt: skip
        disc = np.zeros((n, n), np.uint8)
        cv2.circle(disc, (n // 2, n // 2), int((RING + 2) * scale), 255, -1)
        im[at[1] : at[1] + n, at[0] : at[0] + n][disc > 0] = m[disc > 0]
        x0, y0, x1, y1 = int(w * 0.41), int(h * 0.93), int(w * 0.59), int(h * 0.95)
        cv2.rectangle(im, (x0, y0), (x1, y1), (40, 40, 40), -1)
        cv2.rectangle(im, (x0, y0), (int(x0 + (x1 - x0) * hp), y1), (80, 210, 120), -1)
        return im


def _about(pos, ang, zoom):
    """Ground pixel -> crop pixel, with the player in the middle."""
    a, c = math.radians(-ang), CROP / 2
    r = zoom * np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    return np.hstack([r, (np.array([c, c]) - r @ (np.asarray(pos) * SCALE))[:, None]])


def _meet(a, b):
    d = np.linalg.norm(a[:, None] - b[None], axis=2)
    i, j = np.unravel_index(d.argmin(), d.shape)
    return (a[i] + b[j]) / 2


# -- walks -----------------------------------------------------------------------------------------------------------
def along(area, edge, back=False):
    line = area.edges[edge]
    return line[::-1] if back else line


def walk(points, speed, hz):
    """Points every 1/hz seconds along a line, with the direction of travel."""
    points = np.asarray(points, float)
    d = np.r_[0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))]
    s = np.arange(0, d[-1], speed / hz)
    p = np.stack([np.interp(s, d, points[:, k]) for k in (0, 1)], 1)
    ahead = np.stack([np.interp(np.minimum(s + 4, d[-1]), d, points[:, k]) for k in (0, 1)], 1)  # fmt: skip
    v = ahead - p
    yaw = np.arctan2(v[:, 1], v[:, 0])
    if len(yaw) > 1:
        yaw[-1] = yaw[-2]
    return p, yaw


def survey(area, *, turning=False, hz=2.5):
    """One long tour over every road, both ways (drops one way), with a look around at every crossing and at the bridge.

    Returns (frames, events, truth): events carry the level the person set and named marks at the crossings."""
    rng = np.random.default_rng(area.seed * 7 + 1)
    todo = {
        (e, b)
        for e in area.edges
        for b in (False, True)
        if not (b and e in area.one_way)
    }
    here, path = (0, 0), []
    while todo:  # nearest road not walked yet, over roads that may be walked
        best = _route(area, here, lambda e, b: (e, b) in todo)
        for e, b in best:
            path.append((e, b))
            todo.discard((e, b))
            here = e[0] if b else e[1]
    out, marks, levels, truth, t = [], [], [], [], 0.0
    seen = set()

    def add(p, yaw, level):
        nonlocal t
        out.append(
            Frame(
                t,
                area.minimap(p, yaw, rng, turning=turning),
                area.scene(p, yaw, level, rng),
            )
        )
        truth.append((float(p[0]), float(p[1]), level))
        t += 1 / hz

    def spin(p, yaw, level):
        for k in range(12):
            add(p, yaw + k * math.tau / 12, level)

    for e, b in path:
        level = area.level_of(e)
        if not levels or levels[-1]["level"] != level:
            levels.append({"t": t, "level": level})
        a, z = (e[1], e[0]) if b else e
        pts, yaws = walk(along(area, e, b), WALK, hz)
        if a not in seen:
            seen.add(a)
            marks.append({"t": t, "name": _name(a)})
            spin(pts[0], yaws[0], level)
        turned = False
        for p, y in zip(pts, yaws):
            add(p, y, level)
            if e in (area.upper, area.lower) and not turned and np.linalg.norm(p - area.crossing) < WALK / hz:  # fmt: skip
                turned = True
                spin(p, y, level)
        if z not in seen:
            seen.add(z)
            marks.append({"t": t, "name": _name(z)})
            spin(pts[-1], yaws[-1], level)
    return out, {"marks": marks, "levels": levels}, truth


def _name(node):
    return f"{node[0]},{node[1]}"


def _route(area, start, wanted):
    """Shortest list of (edge, backwards) from ``start`` whose last road is ``wanted``."""
    from heapq import heappop, heappush

    heap, n, done = [(0.0, 0, start, [])], 0, set()
    while heap:
        d, _, x, path = heappop(heap)
        if path and wanted(*path[-1]):
            return path
        if x in done:
            continue
        done.add(x)
        for e in area.edges:
            for b in (False, True):
                if (e[1] if b else e[0]) == x and not (b and e in area.one_way):
                    n += 1
                    long = len(area.edges[e]) * 2
                    heappush(heap, (d + long, n, e[0] if b else e[1], path + [(e, b)]))
    raise ValueError("the area is not connected")


# -- one trial ------------------------------------------------------------------------------------------------------
GROUPS = ("same_road", "other_road", "twin_mist", "bridge_clear", "bridge_mist", "twin_blind", "teleport")  # fmt: skip


def trial(area, group: str, k: int, *, turning=False, hz=HZ, fight=None):
    """Walk on a road, fight and drift away, stand still. Returns (frames, events, answers).
    ``fight``: a fixed fight length in seconds (the sweep); the roads and the place stay the same."""
    fixed_s = fight
    rng = np.random.default_rng([area.seed, GROUPS.index(group), k])
    edges = list(area.edges)
    plain = [e for e in edges if e not in (area.upper, area.lower) and P not in e and Q not in e]  # fmt: skip
    if group in ("bridge_clear", "bridge_mist"):
        end_edge = area.upper if k % 2 else area.lower
        end = area.crossing + rng.uniform(-3, 3, 2)
        first = plain
    elif group in ("twin_mist", "twin_blind"):
        c = P if k % 2 else Q
        end_edge = next(e for e in edges if c in e)
        end = area.nodes[c] + rng.uniform(-4, 4, 2)
        first = plain
    else:
        end_edge = plain[int(rng.integers(len(plain)))]
        line = area.edges[end_edge]
        end = line[int(len(line) * rng.uniform(0.12, 0.88))] + rng.uniform(-3, 3, 2)
        first = plain
    if group == "same_road":
        start_edge = end_edge
    else:  # a road the fight can really drift away from
        far = [e for e in first if e != end_edge]
        mid = {e: np.linalg.norm(area.edges[e][len(area.edges[e]) // 2] - end) for e in far}  # fmt: skip
        good = [e for e in far if 60 < mid[e] < 330] or far
        start_edge = good[int(rng.integers(len(good)))]
    line = area.edges[start_edge]
    a = int(len(line) * 0.1)
    before, yaws = walk(line[a : a + 28], WALK, hz)
    fight_s = float(rng.uniform(92, 140) if k % 2 == 0 or group in ("twin_mist", "bridge_clear") else rng.uniform(40, 80))  # fmt: skip
    if (
        group == "twin_blind"
    ):  # long enough in the dark to run to either double; else the place would not be ambiguous
        far = max(np.linalg.norm(area.nodes[c] - before[-1]) for c in (P, Q))
        fight_s = max(fight_s, (far / RUN + 4) / 0.88 + 2)
    fight_s = fight_s if fixed_s is None else float(fixed_s)
    n = int(fight_s * hz)
    s = np.linspace(0, 1, n)[:, None]
    ease = s * s * (3 - 2 * s)
    base = before[-1] + (end - before[-1]) * ease
    r, w, ph = rng.uniform(8, 15), rng.uniform(0.25, 0.45), rng.uniform(0, math.tau)
    tt = np.arange(n) / hz
    win = np.clip(np.minimum(s[:, 0] * 10, (1 - s[:, 0]) * 10), 0, 1)[:, None]
    ring = np.stack([np.cos(tt * w + ph), np.sin(tt * w * 1.3 + ph)], 1) * r * win
    fight = np.clip(base + ring, 45, area.size - 45)
    fyaw = yaws[-1] + np.cumsum(rng.normal(0, 0.22, n))  # the camera swings about
    hidden = np.zeros(n, bool)
    for _ in range(int(fight_s // 25)):  # bursts cover the map for 1 to 3 seconds
        i = int(rng.integers(5, max(6, n - int(4 * hz))))
        hidden[i : i + int(rng.uniform(1, 3) * hz)] = True
    if group == "twin_blind":
        i = int(n * 0.12)
        hidden[i : n - int(2 * hz)] = True
    mist = group in ("twin_mist", "twin_blind", "bridge_mist")
    lvl0, lvl1 = area.level_of(start_edge), area.level_of(end_edge)
    out, t = [], 0.0
    for p, y in zip(before, yaws):
        out.append(Frame(t, area.minimap(p, y, rng, turning=turning), area.scene(p, y, lvl0, rng)))  # fmt: skip
        t += 1 / hz
    t_start = t
    track = [tuple(map(float, p)) for p in before]
    for i in range(n):
        p, y = fight[i], float(fyaw[i])
        foes = [p + 9 * np.array([math.cos(i / 9 + q), math.sin(i / 9 + q)]) for q in (0, 2, 4)]  # fmt: skip
        out.append(
            Frame(
                t,
                area.minimap(p, y, rng, turning=turning, hidden=bool(hidden[i]), enemies=foes, text=rng.random() < 0.25),
                area.scene(p, y, lvl0 if i < n * 0.8 else lvl1, rng, mist=mist),
            )
        )  # fmt: skip
        track.append(tuple(map(float, p)))
        t += 1 / hz
    segment, load = 0, 0.0
    if group == "teleport":  # beaten, a loading screen, and somewhere else
        load = float(rng.uniform(2, 6))
        for _ in range(int(load * hz)):
            out.append(Frame(t, None, None, 0, "loading"))
            t += 1 / hz
        segment = 1
        c = list(area.nodes)[int(rng.integers(len(area.nodes)))]
        end_edge = next(e for e in edges if c in e)
        lvl1 = area.level_of(end_edge)
        end = area.nodes[c].copy()
    t_end, last = t, end if group == "teleport" else fight[-1]
    still = np.clip(last, 45, area.size - 45)
    for i in range(int(9 * hz)):
        y = float(fyaw[-1]) + i * 0.09
        out.append(Frame(t, area.minimap(still, y, rng, turning=turning), area.scene(still, y, lvl1, rng, mist=mist), segment))  # fmt: skip
        t += 1 / hz
    far = sorted(area.nodes, key=lambda c: -np.linalg.norm(area.nodes[c] - still))
    goal = far[int(rng.integers(3, 9))]
    events = {"goal": _name(goal), "fight": [round(t_start, 3), round(t_end, 3)]}
    answers = {
        "group": group, "place": [float(still[0]), float(still[1])], "level": lvl1, "edge": [list(end_edge[0]), list(end_edge[1])],
        "goal": list(goal), "clock_from": round(t_end, 3), "fight_s": round(fight_s, 1), "resolvable": group in GROUPS[:4],
        "moved_m": round(float(np.linalg.norm(still - before[-1])), 1), "track": track,
    }  # fmt: skip
    return out, events, answers
