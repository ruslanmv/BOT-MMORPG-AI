"""The route map, the position tracker and the three ways to treat a fight.

The mapper hears: pictures, time, capture state, the goal, the marks of the survey and the two ends of a fight. It never
opens the answers. Positions are minimap pixels on its own map; the first picture of the survey is (0, 0).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import asdict, dataclass
from heapq import heappop, heappush
from pathlib import Path

import numpy as np
from calibrate import CROP, readable
from register import Look, Pose, Rules, alike, look, match, view

STRATEGIES = ("freeze", "continuous", "temporary")


@dataclass(frozen=True)
class Settings:
    """One set of numbers for all three strategies."""

    speed: float = 13.0  # pixels per second: faster than any walk seen in the survey
    drift: float = 0.03  # of the tracked way
    start: float = 12.0  # pixels: the search circle right after a verified place
    tile: float = 22.0  # a new ground picture after this way
    node: float = 15.0  # a new route point after this way
    join: float = 10.0  # route points this near (same level) are one point
    closer: float = 3.0  # another known point counts as reached when it is this much nearer than the last one
    own: float = 3.0  # a named place this far from every point gets its own
    beside: float = 21.0  # the player must be this near a route to get advice
    ahead: float = 36.0  # advice points this far along the way
    steady: int = 5  # pictures in a row must agree on the place
    wobble: float = 5.0
    rival: float = 0.55  # another place with this share of the evidence is a real rival
    view_min: float = 0.6
    view_gap: float = 0.1
    ring: float = 238.0
    turning: bool = False


def config_hash(settings=Settings(), rules=Rules()) -> str:
    text = json.dumps([asdict(settings), asdict(rules)], sort_keys=True)
    return hashlib.sha256(text.encode()).hexdigest()[:12]


@dataclass
class Tile:
    """Ground seen at one place: feature points in map coordinates."""

    x: float
    y: float
    level: str
    xy: np.ndarray
    des: np.ndarray


class RouteMap:
    def __init__(self):
        self.tiles: list[Tile] = []
        self.views: list[tuple] = []  # x, y, level, small picture
        self.nodes: list[tuple] = []  # x, y, level
        self.edges: dict[tuple, float] = {}  # (from, to) -> length, only as walked
        self.marks: dict[str, int] = {}  # name -> route point

    def add_tile(self, pose: Pose, level, seen: Look):
        if seen.des is None:
            return
        c, s = math.cos(pose.turn), math.sin(pose.turn)
        xy = seen.xy @ np.array([[c, s], [-s, c]]) + pose.at
        self.tiles.append(Tile(pose.x, pose.y, level, xy.astype(np.float32), seen.des))

    def near_tile(self, at, level=None):
        d = [math.hypot(t.x - at[0], t.y - at[1]) for t in self.tiles if level in (None, t.level)]  # fmt: skip
        return min(d, default=math.inf)

    def near_node(self, at, level=None, r=math.inf):
        best = (r, None)
        for i, (x, y, lv) in enumerate(self.nodes):
            if level in (None, lv):
                d = math.hypot(x - at[0], y - at[1])
                if d < best[0]:
                    best = (d, i)
        return best[1]

    def link(self, a, b):
        if a is not None and a != b:
            p, q = self.nodes[a], self.nodes[b]
            self.edges[(a, b)] = math.hypot(p[0] - q[0], p[1] - q[1])

    def way(self, start, goal):
        """Shortest way over links that somebody really walked, in that direction."""
        out = {}
        for (a, b), d in self.edges.items():
            out.setdefault(a, []).append((b, d))
        heap, done = [(0.0, start, None)], {}
        while heap:
            d, x, back = heappop(heap)
            if x in done:
                continue
            done[x] = back
            if x == goal:
                path = [x]
                while done[path[-1]] is not None:
                    path.append(done[path[-1]])
                return path[::-1]
            for y, w in out.get(x, ()):
                if y not in done:
                    heappush(heap, (d + w, y, x))
        return None

    # -- save and load ---------------------------------------------------------------------------------------------
    def save(self, path):
        """Written next to the old file first, so a crash never leaves half a map."""
        path = Path(path)
        ends = np.cumsum([len(t.xy) for t in self.tiles])
        info = {"version": 1, "nodes": self.nodes, "edges": [[a, b, d] for (a, b), d in self.edges.items()], "marks": self.marks,
                "tiles": [[t.x, t.y, t.level] for t in self.tiles], "views": [list(v[:3]) for v in self.views]}  # fmt: skip
        tmp = path.with_suffix(".part.npz")
        np.savez(
            tmp, info=np.frombuffer(json.dumps(info).encode(), np.uint8), ends=ends,
            xy=np.concatenate([t.xy for t in self.tiles]) if self.tiles else np.zeros((0, 2), np.float32),
            des=np.concatenate([t.des for t in self.tiles]) if self.tiles else np.zeros((0, 128), np.float32),
            views=np.stack([v[3] for v in self.views]) if self.views else np.zeros((0, 36, 64), np.float32),
        )  # fmt: skip
        os.replace(tmp, path)

    @classmethod
    def load(cls, path) -> "RouteMap":
        m = cls()
        with np.load(path, allow_pickle=False) as z:
            info = json.loads(z["info"].tobytes())
            if info["version"] != 1:
                raise ValueError("this map was made by another version")
            a = 0
            for (x, y, lv), b in zip(info["tiles"], z["ends"]):
                m.tiles.append(Tile(x, y, lv, z["xy"][a:b], z["des"][a:b]))
                a = b
            m.views = [(*v, p) for v, p in zip(info["views"], z["views"])]
        m.nodes = [tuple(n) for n in info["nodes"]]
        m.edges = {(a, b): d for a, b, d in info["edges"]}
        m.marks = info["marks"]
        return m

    def fingerprint(self) -> str:
        return hashlib.sha256(json.dumps([self.nodes, sorted(self.edges)]).encode()).hexdigest()[:12]  # fmt: skip


def places(m: RouteMap, seen: Look, s: Settings, rules: Rules, around=None, r=math.inf):
    """Every place on the map where this picture fits: [(pose, evidence)], strongest first."""
    found = []
    for t in m.tiles:
        if around is not None and math.hypot(t.x - around[0], t.y - around[1]) > r + 70:
            continue
        p = match(seen, t.xy, t.des, turning=s.turning, rules=rules)
        if p is not None and (around is None or np.hypot(*(p.at - around)) <= r):
            found.append(p)
    found.sort(key=lambda p: -p.inliers)
    out = []
    for p in found:
        if all(np.hypot(*(p.at - q.at)) > 12 for q in out):
            out.append(p)
    return out


class Mapper:
    """One agent. ``strategy`` only changes what a fight does to the position and to the saved map."""

    def __init__(self, m: RouteMap, strategy="temporary", settings=Settings(), rules=Rules()):  # fmt: skip
        if strategy not in STRATEGIES:
            raise ValueError(strategy)
        self.m, self.strategy, self.s, self.rules = m, strategy, settings, rules
        self.pose, self.level, self.r = None, None, math.inf
        self.mode, self.goal, self.checkpoint = "find", None, None
        self.recent: list = []  # own ground pictures of the last minute, never saved
        self.last_node, self.t, self.segment = None, None, None
        self.agree: list = []
        self.trail: list = []  # the temporary track: (t, x, y, circle)
        self.why = "looking for the place"
        self.written = []  # links written during a fight

    # -- events ----------------------------------------------------------------------------------------------------
    def set_goal(self, name):
        self.goal = name

    def fight_starts(self):
        """A new wave before the place was verified again keeps the first checkpoint (plan: kept through waves)."""
        if self.checkpoint is None or self.mode == "route":
            self.checkpoint = {"pose": self.pose, "level": self.level, "goal": self.goal, "node": self.last_node}  # fmt: skip
        self.mode = "fight"
        self.trail, self.agree = [], []

    def fight_ends(self):
        self.mode, self.agree = "find", []
        self.recent = [] if self.strategy == "freeze" else self.recent

    # -- one picture -----------------------------------------------------------------------------------------------
    def step(self, f) -> dict:
        s = self.s
        dt = 0.0 if self.t is None else f.t - self.t
        self.t = f.t
        if self.segment is not None and f.segment != self.segment:  # loading, a cut: could be anywhere now  # fmt: skip
            self.pose, self.r, self.recent, self.last_node = None, math.inf, [], None
            self.agree, self.trail = [], []
            if self.mode == "route":
                self.mode = "find"
        self.segment = f.segment
        if f.map is None or not readable(f.map, s.ring):
            self.r += s.speed * dt
            self.agree = []
            self.why = f.reason if f.reason != "ok" else "the minimap cannot be read"
            return self._out()
        if self.mode == "fight":
            if self.strategy == "freeze":
                self.r += s.speed * dt
                self.why = "fight: the old place is kept"
                return self._out()
            seen = look(f.map, self.rules)
            self._follow(seen, dt)
            self.why = "fight: tracked apart" if self.strategy == "temporary" else "fight: written to the map"  # fmt: skip
            if self.pose is not None:
                self.trail.append((round(f.t, 2), self.pose.x, self.pose.y, self.r))
            if self.strategy == "continuous" and self.pose is not None:
                self._write(seen)
            return self._out()
        seen = look(f.map, self.rules)
        if self.mode == "route":
            self._follow(seen, dt)
            if self.r > 4 * s.start:
                self.mode, self.agree = "find", []
            return self._out(self._advice())
        self._follow(seen, dt)
        return self._out(self._find(seen, f.scene))

    def _follow(self, seen, dt) -> bool:
        """Small steps against the newest own ground pictures, then against the map inside the circle."""
        s = self.s
        if self.pose is None:
            return False
        for t in reversed(self.recent[-4:]):
            p = match(seen, t.xy, t.des, turning=s.turning, rules=self.rules)
            if p is not None and np.hypot(*(p.at - self.pose.at)) <= s.speed * max(dt, 0.2) * 1.6 + 6 + self._lost:  # fmt: skip
                way = float(np.hypot(*(p.at - self.pose.at)))
                self.r += s.drift * way
                self._lost = 0.0
                self.pose = p
                self._keep(seen)
                return True
        if self.r < 6 * s.start:  # the known map is a second, drift-free opinion
            fits = places(self.m, seen, s, self.rules, self.pose.at, self.r + 6)
            if len(fits) == 1:
                self.pose, self._lost = fits[0], 0.0
                self._keep(seen)
                return True
        self.r += s.speed * dt
        self._lost += s.speed * dt
        return False

    _lost = 0.0

    def _keep(self, seen):
        if not self.recent or np.hypot(self.recent[-1].x - self.pose.x, self.recent[-1].y - self.pose.y) > self.s.tile:  # fmt: skip
            tmp = RouteMap()
            tmp.add_tile(self.pose, self.level, seen)
            self.recent = (self.recent + tmp.tiles)[-30:]

    def _write(self, seen):
        """What `continuous` does in a fight: every accepted movement becomes map and route."""
        m, s = self.m, self.s
        if self._lost > 0:
            return
        if m.near_tile(self.pose.at, self.level) > s.tile:
            m.add_tile(self.pose, self.level, seen)
        before = set(m.edges)
        self.last_node = extend(m, self.last_node, self.pose.at, self.level, s)
        self.written += [e for e in m.edges if e not in before]

    # -- after a fight: which place is this? --------------------------------------------------------------------------
    def _find(self, seen, scene):
        """Several pictures in a row must agree on one place and one level, and no rival may be left."""
        s, m = self.s, self.m
        around = (
            None if self.pose is None or not math.isfinite(self.r) else self.pose.at
        )
        fits = places(m, seen, s, self.rules, around, self.r)
        if not fits:
            self.agree, self.why = [], "this ground is not on the map near me"
            return None
        fits = [p for p in fits if p.inliers >= s.rival * fits[0].inliers]
        guesses = []
        for p in fits:
            levels = {
                lv for x, y, lv in m.nodes if math.hypot(x - p.x, y - p.y) < s.beside
            }
            guesses += [(p, lv) for lv in sorted(levels)]
        if not guesses:
            self.agree, self.why = [], "no known route here"
            return None
        if len(guesses) == 1:
            self.agree.append((self.t, *guesses[0]))
        else:
            v = view(scene)
            score = []
            for p, lv in guesses:
                known = [w[3] for w in m.views if w[2] == lv and math.hypot(w[0] - p.x, w[1] - p.y) < 18]  # fmt: skip
                score.append(max((alike(v, k) for k in known), default=0.0))
            order = np.argsort(score)[::-1]
            best, second = score[order[0]], score[order[1]]
            if best >= s.view_min and best - second >= s.view_gap:
                self.agree.append((self.t, *guesses[order[0]]))
            elif v is None or best < s.view_min:
                pass  # this picture says nothing: neither for nor against
            names = " or ".join(f"({p.x:.0f},{p.y:.0f}) {lv}" for p, lv in guesses[:3])
            self.why = f"could be {names}"
        self.agree = self.agree[-s.steady :]
        if len(self.agree) < s.steady:
            return None
        _, p, lv = self.agree[-1]
        # the same level, and every step between two pictures no longer than walking allows (2026-12-27: it compared
        # all pictures with the last one within 5 pixels, so a walking player was never found)
        steps = zip(self.agree, self.agree[1:])
        if any(l2 != lv for _, _, l2 in self.agree) or any(
            np.hypot(*(b.at - a.at)) > s.speed * (tb - ta) + s.wobble
            for (ta, a, _), (tb, b, _) in steps
        ):
            self.why = "the last pictures do not agree"
            return None
        self.pose, self.level, self.r, self.mode = p, lv, s.start, "route"
        self.checkpoint = None  # verified: the next fight saves a new one
        self.recent, self._lost, self.why = [], 0.0, ""
        self.last_node = m.near_node(p.at, lv, s.beside)
        return self._advice()

    def _advice(self):
        s, m = self.s, self.m
        a = m.near_node(self.pose.at, self.level, s.beside)
        goal = m.marks.get(self.goal)
        if a is None or goal is None:
            self.why = "no known route here" if a is None else "no goal"
            return None
        way = m.way(a, goal)
        if way is None:
            self.why = "no walked way from here to the goal"
            return None
        long, i = 0.0, 0
        while i + 1 < len(way) and long < s.ahead:
            long += m.edges[(way[i], way[i + 1])]
            i += 1
        x, y, _ = m.nodes[way[i]]
        self.why = ""
        return {"go_to": [round(x, 1), round(y, 1)], "way": way[: i + 1], "at_goal": len(way) == 1}  # fmt: skip

    def _out(self, advice=None) -> dict:
        p = self.pose
        return {
            "t": round(self.t, 3), "mode": self.mode, "at": None if p is None else [round(p.x, 1), round(p.y, 1)],
            "level": self.level, "circle": None if not math.isfinite(self.r) else round(self.r, 1),
            "advice": advice, "why": self.why,
        }  # fmt: skip


def extend(m: RouteMap, last, at, level, s: Settings):
    """Go on with the route: a new point, or an old one met again. Links run only the way they were walked."""
    if last is not None:
        x, y, lv = m.nodes[last]
        here = math.hypot(x - at[0], y - at[1])
        if lv == level and here < s.node:
            # a road often ends less than one step after its last point: standing on another known point counts as reaching
            # it (2026-12-27: the way back to such a crossing was never written, "no walked way" in 4 of 40 trials)
            old = m.near_node(at, level, s.join)
            if old is None or old == last:
                return last
            x, y, _ = m.nodes[old]
            if math.hypot(x - at[0], y - at[1]) + s.closer > here:
                return last
            m.link(last, old)
            return old
    old = m.near_node(at, level, s.join)
    if old is None:
        m.nodes.append((round(float(at[0]), 1), round(float(at[1]), 1), level))
        old = len(m.nodes) - 1
    m.link(last, old)
    return old


def build(frames, events, settings=Settings(), rules=Rules()):
    """Milestone 2: the map from survey walks. Returns (map, log); the log has the mapper's own place for every picture."""
    s, m = settings, RouteMap()
    marks, levels = list(events["marks"]), list(events["levels"])
    level, last, pose, seg, log = "ground", None, None, 0, []
    recent: list = []
    for f in frames:
        while levels and levels[0]["t"] <= f.t + 1e-6:
            new = levels.pop(0)["level"]
            if new != level and last is not None and pose is not None:
                # the person walked on without a break: join the two levels here
                m.nodes.append((round(pose.x, 1), round(pose.y, 1), new))
                m.edges[(last, len(m.nodes) - 1)] = 0.1
                m.edges[(len(m.nodes) - 1, last)] = 0.1
                last = len(m.nodes) - 1
            level = new
        if f.segment != seg:
            seg, last, recent, pose = f.segment, None, [], None
        if f.map is None or not readable(f.map, s.ring):
            log.append(None)
            continue
        seen = look(f.map, rules)
        if not m.tiles:
            pose = Pose(0.0, 0.0, 0.0, 0, 0.0)
        else:
            old, pose = pose, None
            if (
                old is not None
            ):  # known ground first (no drift), then the newest pictures
                known = sorted(
                    m.tiles, key=lambda t: math.hypot(t.x - old.x, t.y - old.y)
                )[:3]
                fits = [
                    match(seen, t.xy, t.des, turning=s.turning, rules=rules)
                    for t in known + recent[-1:]
                ]
                fits = [
                    p
                    for p in fits
                    if p and np.hypot(*(p.at - old.at)) < s.speed * 0.4 * 2 + 8
                ]
                if fits:
                    top = sorted(fits, key=lambda p: -p.inliers)[:3]
                    w = np.array([p.inliers for p in top], float)
                    xy = (np.array([p.at for p in top]) * w[:, None]).sum(0) / w.sum()
                    pose = Pose(
                        float(xy[0]),
                        float(xy[1]),
                        top[0].turn,
                        top[0].inliers,
                        top[0].rest,
                    )
            else:
                fits = places(m, seen, s, rules)
                if len(fits) == 1:
                    pose = fits[0]
            if pose is None:
                last = None  # lost: never draw a line across what nobody saw
                log.append(None)
                pose = old
                recent = []
                continue
        if m.near_tile(pose.at, level) > s.tile:
            m.add_tile(pose, level, seen)
        tmp = RouteMap()
        tmp.add_tile(pose, level, seen)
        recent = tmp.tiles
        v = view(f.scene)
        # keep a scene picture when nothing like it is kept at this place and level (2026-12-27: comparing with the last
        # kept picture only left 2 views of the upper bridge level, none near the bridge, because the railing looks alike)
        near = [
            w[3]
            for w in m.views
            if w[2] == level and math.hypot(w[0] - pose.x, w[1] - pose.y) < 18
        ]
        if v is not None and all(alike(v, w) < 0.93 for w in near):
            m.views.append((round(pose.x, 1), round(pose.y, 1), level, v))
        last = extend(m, last, pose.at, level, s)
        while marks and marks[0]["t"] <= f.t + 1e-6:
            name = marks.pop(0)["name"]
            # a named place is a point of its own: roads meet there, and every later visit ends on it (2026-12-27: a
            # crossing between two points was missed by half a pixel, and with it the way back)
            if m.near_node(pose.at, level, s.own) is None:
                m.nodes.append((round(pose.x, 1), round(pose.y, 1), level))
                m.link(last, len(m.nodes) - 1)
                last = len(m.nodes) - 1
            at = m.near_node(pose.at, level, s.beside)
            m.marks[name] = last if at is None else at
        log.append((pose.x, pose.y, level))
    return m, log


assert CROP == 192
