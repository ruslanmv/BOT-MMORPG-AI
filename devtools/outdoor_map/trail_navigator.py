"""Local north-up map adviser. Inputs are images and one area's walking memory.

The output is guidance, never game input. See NAVIGATOR.md for usage.
"""

from __future__ import annotations

import argparse
import base64
import heapq
import json
import math
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

import bigmap
import memory
import register as rg

CENTER = 96
SNAP = 4.0
GAP = 4.0


def minimap(image, radius=100):
    """Normalize either a minimap screenshot or the top left of a gameplay HUD."""
    if image is None or not 34 <= radius <= 300:
        raise ValueError("missing image or unsupported minimap radius")
    corner = image[: int(radius * 2.6), : int(radius * 3.2)]
    mask = cv2.inRange(
        cv2.cvtColor(corner, cv2.COLOR_BGR2HSV), (88, 220, 230), (100, 255, 255)
    )
    _, _, stats, centers = cv2.connectedComponentsWithStats(mask)
    candidates = [
        p
        for (_, _, w, h, area), p in zip(stats[1:], centers[1:])
        if 0.008 <= area / radius**2 <= 0.05
        and max(w, h) < 0.34 * radius
        and min(*p, corner.shape[1] - p[0], corner.shape[0] - p[1]) >= radius * 0.8
    ]
    if len(candidates) != 1:
        raise ValueError("need one clear minimap arrow")
    x, y = candidates[0]
    k = 90 / radius
    return cv2.warpAffine(
        corner, np.array([[k, 0, CENTER - k * x], [0, k, CENTER - k * y]]), (192, 192)
    )


@dataclass
class Alignment:
    center: np.ndarray
    scale: float
    matches: int
    residual: float

    def project(self, delta):
        return self.center + self.scale * np.asarray(delta)


def align(world, crop):
    """Match terrain independently, then cross-check the world-map player icon."""
    if world is None:
        raise ValueError("missing world map")
    icon = bigmap.read(world).player
    if icon is None:
        raise ValueError("world map must be centered near the player")
    arrow = np.array(icon) * [world.shape[1] / bigmap.W, world.shape[0] / bigmap.H]
    sift = cv2.SIFT_create(contrastThreshold=0.01)
    mask = np.zeros((192, 192), np.uint8)
    cv2.circle(mask, (96, 96), 78, 255, -1)
    cv2.circle(mask, (96, 96), 15, 0, -1)
    a, da = sift.detectAndCompute(cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY), mask)
    b, db = sift.detectAndCompute(cv2.cvtColor(world, cv2.COLOR_BGR2GRAY), None)
    if da is None or db is None or len(db) < 2:
        raise ValueError("insufficient map features")
    pairs = [
        m
        for m, n in cv2.BFMatcher().knnMatch(da, db, k=2)
        if m.distance < 0.8 * n.distance
    ]
    if len(pairs) < 14:
        raise ValueError("too few map landmarks")
    p = np.array([a[m.queryIdx].pt for m in pairs]) - CENTER
    q = np.array([b[m.trainIdx].pt for m in pairs])
    matrix, keep = cv2.estimateAffinePartial2D(p, q, ransacReprojThreshold=5)
    if matrix is None:
        raise ValueError("map geometry disagrees")
    good = keep.ravel().astype(bool)
    scale = float(matrix[0, 0])
    if (
        good.sum() < max(14, len(pairs) * 0.4)
        or min(p[good].std(0)) < 16
        or not 1.2 < scale < 12
        or abs(math.atan2(matrix[1, 0], scale)) > math.radians(2)
    ):
        raise ValueError("uncertain, rotated or incompatible map")
    offsets = q[good] - p[good] * scale
    center = np.median(offsets, axis=0)
    error = float(np.linalg.norm(offsets - center, axis=1).mean() / scale)
    if error > 1.5 or np.linalg.norm(center - arrow) > 6 * scale:
        raise ValueError("map position does not match the minimap")
    return Alignment(center, scale, int(good.sum()), error)


def locate(keys, crop, previous=None):
    """Require two distinct saved views in one area to agree on position."""
    seen = rg.look(crop)
    if previous is not None:
        keys = sorted(keys, key=lambda pair: math.dist(pair[1], previous))[:16]
    votes = []
    for look, at in keys:
        match = rg.match(seen, look.xy, look.des)
        if match is not None:
            votes.append((match.inliers, at + match.at, at))
    if not votes:
        raise ValueError("unrecognized minimap")
    strength, best, anchor = max(votes, key=lambda v: v[0])
    if any(n >= strength * 0.8 and math.dist(v, best) > 5 for n, v, _ in votes):
        raise ValueError("ambiguous minimap position")
    close = [
        v for _, v, a in votes if math.dist(v, best) < 3 and math.dist(anchor, a) > 3
    ]
    if not close:
        raise ValueError("no second view to confirm position")
    return np.median([best, *close], axis=0), strength


def terrain(world):
    g = bigmap.read(world)
    small = cv2.resize(world, (bigmap.W, bigmap.H), interpolation=cv2.INTER_AREA)
    hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
    land = cv2.inRange(hsv, (12, 25, 48), (75, 240, 240)) > 0
    clear = land & ~g.water
    # The arrow's dark cyan rim looks like water. Never fill through a
    # shoreline. Only a marker completely surrounded by land can be filled.
    if g.player is not None:
        y, x = np.ogrid[: bigmap.H, : bigmap.W]
        d = np.hypot(x - g.player[0], y - g.player[1])
        if clear[(d >= 16) & (d < 20)].all():
            clear[d < 16] = True
    clear = bigmap._masked(clear)
    return g.road & clear, clear


def make_graph(data, origin, scale, center, road, clear):
    """Rasterize only consecutive, short steps. Junctions share a visited cell."""
    pts = np.asarray(data["visited"], float)
    if len(pts) < 2 or pts.ndim != 2 or pts.shape[1] != 2 or not np.isfinite(pts).all():
        raise ValueError("no saved trail")
    starts = set(data["starts"])
    if 0 not in starts:
        raise ValueError("missing session boundaries")
    hazards = [
        np.array(p)
        + 5 * np.array([math.sin(math.radians(w)), -math.cos(math.radians(w))])
        for p, w in data["walls"]
    ]
    graph, surface = {}, {}
    height, width = clear.shape
    scale = np.asarray(scale)

    def usable(node):
        if node not in surface:
            x, y = np.rint((np.asarray(node) - origin) * scale + center).astype(int)
            if (
                not (0 <= x < width and 0 <= y < height)
                or not clear[y, x]
                or any(math.dist(node, p) < 3.5 for p in hazards)
            ):
                surface[node] = None
            else:
                surface[node] = bool(road[y, x])
        return surface[node] is not None

    for idx, (p, q) in enumerate(zip(pts, pts[1:]), 1):
        gap = math.dist(p, q)
        if idx in starts or gap > GAP or gap == 0:
            continue
        a = tuple(map(int, np.rint(p)))
        for sample in np.linspace(p, q, math.ceil(gap * 2) + 1)[1:]:
            b = tuple(map(int, np.rint(sample)))
            if a == b:
                continue
            if usable(a) and usable(b):
                # Check the whole edge, including narrow streams between cells.
                pixels = np.linspace(
                    (np.array(a) - origin) * scale + center,
                    (np.array(b) - origin) * scale + center,
                    math.ceil(max(scale) * 2) + 1,
                )
                x, y = np.rint(pixels).astype(int).T
                if clear[y, x].all():
                    cost = math.dist(a, b) * (1 if surface[a] and surface[b] else 2.5)
                    graph.setdefault(a, {})[b] = cost
                    graph.setdefault(b, {})[a] = cost
            a = b
    return graph, surface


def nearest(graph, pos):
    if not graph or pos is None:
        raise ValueError("no known trail")
    p = min(graph, key=lambda v: math.dist(pos, v))
    if math.dist(pos, p) > SNAP:
        raise ValueError("outside known trails")
    return p


def search(graph, start, blocked=()):
    """Weighted Dijkstra. Rebuild the tree if the character moves or a way closes."""
    closed = set(blocked)
    if start in closed:
        raise ValueError("current position blocked")
    parent, cost = {start: None}, {start: 0.0}
    queue = [(0.0, start)]
    while queue:
        value, a = heapq.heappop(queue)
        if value > cost[a]:
            continue
        for b, w in graph[a].items():
            if b in closed or value + w >= cost.get(b, math.inf):
                continue
            parent[b] = a
            cost[b] = value + w
            heapq.heappush(queue, (cost[b], b))
    return parent, cost


def trace(parent, end):
    if end not in parent:
        raise ValueError("destination unreachable")
    path = [end]
    while parent[path[-1]] is not None:
        path.append(parent[path[-1]])
    return path[::-1]


def choices(graph, surface, pos, goal=None):
    """Suggest separated exploration destinations. Never silently change a requested goal."""
    start = nearest(graph, pos)
    parent, cost = search(graph, start)
    if goal is not None:
        return [trace(parent, nearest(graph, goal))]
    candidates = [v for v in parent if math.dist(v, start) >= 18 and surface[v]]
    if not candidates:
        candidates = [v for v in parent if math.dist(v, start) >= 18]
    paths = []
    while candidates and len(paths) < 3:

        def score(v):
            d = math.dist(v, start)
            separation = min([math.dist(v, r[-1]) for r in paths], default=d)
            return (min(d, 85) + min(separation, 65)) * d / cost[v]

        end = max(candidates, key=score)
        paths.append(trace(parent, end))
        used = {q for p in paths for q in p}
        candidates = [
            v
            for v in candidates
            if math.dist(v, end) >= 18 and len(set(trace(parent, v)) - used) >= 6
        ]
    if not paths:
        raise ValueError("no connected destination far enough away")
    return paths


def ahead(pos, path, blocked=()):
    """Aim along a short section without cutting across a tight bend."""
    distance = np.cumsum([0] + [math.dist(a, b) for a, b in zip(path, path[1:])])
    if math.dist(pos, path[-1]) <= 2 and distance[-1] <= 2:
        return dict(state="arrived", remaining=0)
    target = path[0]
    if math.dist(pos, target) < 2:
        for i, p in enumerate(path[1:], 1):
            dx, dy = p[0] - pos[0], p[1] - pos[1]
            gap = math.hypot(dx, dy)
            if gap > 7 or distance[i] > 9:
                break
            if gap < 0.1:
                continue
            if any(
                abs((q[0] - pos[0]) * dy - (q[1] - pos[1]) * dx) > 1.2 * gap
                for q in path[:i]
            ):
                break
            target = p
    if math.dist(pos, target) < 0.1:
        return dict(state="hold", reason="uncertain next turn")
    if blocked:
        # A bend around a newly closed cell must not be shortcut by lookahead.
        def cuts_corner(point):
            return any(
                tuple(np.rint(q)) in blocked for q in np.linspace(pos, point, 18)
            )

        if cuts_corner(target):
            target = (
                path[0]
                if math.dist(pos, path[0]) > 0.5
                else path[min(1, len(path) - 1)]
            )
            if cuts_corner(target):
                return dict(state="hold", reason="approach blocked")
    bearing = bigmap.compass(target[0] - pos[0], target[1] - pos[1])
    return dict(
        state="follow",
        bearing=round(bearing, 1) % 360,
        target=target,
        remaining=round(float(distance[-1]) + math.dist(pos, path[0]), 1),
    )


class Follower:
    """Keep the chosen branch until it is blocked or the player leaves it."""

    def __init__(self, graph, path):
        self.graph = graph
        self.path = path
        self.index = 0

    def guide(self, pos, blocked=()):
        if pos is None:
            return dict(state="hold", reason="position unavailable")
        closed = set(blocked)
        i = min(
            range(self.index, min(len(self.path), self.index + 15)),
            key=lambda j: math.dist(pos, self.path[j]),
        )
        reroute = math.dist(pos, self.path[i]) > SNAP or not closed.isdisjoint(
            self.path[i:]
        )
        if reroute:
            try:
                start = nearest(self.graph, pos)
                tree, _ = search(self.graph, start, closed)
                self.path = trace(tree, self.path[-1])
            except ValueError as exc:
                return dict(state="hold", reason=str(exc))
            i = 0
        self.index = i
        return dict(rerouted=reroute, **ahead(pos, self.path[i:], closed))


class Navigator:
    """One area per instance. Follow a chosen destination using fresh minimaps."""

    def __init__(self, world, mini, area, radius=100):
        area = Path(area)
        self.radius = radius
        self.crop = minimap(mini, radius)
        self.match = align(world, self.crop)
        self.keys = memory.Localizer.load(area.with_suffix(".npz")).keys
        self.origin, self.inliers = locate(self.keys, self.crop)
        self.last = self.origin
        self.follower = None
        self.ratio = np.array([bigmap.W / world.shape[1], bigmap.H / world.shape[0]])
        self.road, self.clear = terrain(world)
        data = json.loads(area.with_suffix(".json").read_text(encoding="utf-8"))
        self.graph, self.surface = make_graph(
            data,
            self.origin,
            self.match.scale * self.ratio,
            self.match.center * self.ratio,
            self.road,
            self.clear,
        )
        self.check_snap(self.origin)

    def clear_segment(self, pos, target):
        a, b = self.project([pos, target]) * self.ratio
        x, y = (
            np.rint(np.linspace(a, b, math.ceil(math.dist(a, b) * 2) + 1)).astype(int).T
        )
        h, w = self.clear.shape
        return ((x >= 0) & (x < w) & (y >= 0) & (y < h)).all() and self.clear[
            y, x
        ].all()

    def check_snap(self, pos):
        if not self.clear_segment(pos, nearest(self.graph, pos)):
            raise ValueError("unsafe approach to trail")

    def project(self, points):
        return self.match.project(np.asarray(points) - self.origin)

    def plans(self, destination=None):
        goal = None
        if destination is not None:
            goal = (
                self.origin
                + (np.array(destination) - self.match.center) / self.match.scale
            )
            self.check_snap(goal)
        return choices(self.graph, self.surface, self.origin, goal)

    def update(self, frame, end, *, blocked=(), safe=True):
        """End and blocked points are saved area cells. The caller owns safety and input."""
        if not safe:
            return dict(state="hold", reason="safety controller busy")
        try:
            crop = minimap(frame, self.radius)
            pos, _ = locate(self.keys, crop, self.last)
            if math.dist(pos, self.last) > 12:
                raise ValueError("position jumped, recheck map")
            self.check_snap(pos)
        except ValueError as exc:
            return dict(state="hold", reason=str(exc))
        self.last = pos
        end = tuple(end)
        if self.follower is None or self.follower.path[-1] != end:
            try:
                start = nearest(self.graph, pos)
                path = trace(search(self.graph, start)[0], end)
            except ValueError as exc:
                return dict(state="hold", reason=str(exc))
            self.follower = Follower(self.graph, path)
        cue = self.follower.guide(pos, blocked)
        if cue["state"] == "follow" and not self.clear_segment(pos, cue["target"]):
            return dict(state="hold", reason="unsafe turn")
        return dict(position=pos.round(2).tolist(), **cue)


def summarize(nav, paths):
    result = []
    for path in paths:
        lengths = [math.dist(a, b) for a, b in zip(path, path[1:])]
        road = sum(d for d, v in zip(lengths, path[1:]) if nav.surface[v])
        result.append(
            dict(
                points=path,
                road=round(100 * road / max(sum(lengths), 1)),
                length=round(sum(lengths), 1),
                next=ahead(nav.origin, path),
            )
        )
    return dict(
        state="preview",
        player=nav.origin.round(2).tolist(),
        world=nav.match.center.round(2).tolist(),
        scale=nav.match.scale,
        landmarks=nav.match.matches,
        inliers=nav.inliers,
        routes=result,
    )


def write_page(nav, world, data, file):
    """Keep local map terrain and the minimap only. No account or full HUD."""

    def encode(img):
        ok, blob = cv2.imencode(".jpg", img, [int(cv2.IMWRITE_JPEG_QUALITY), 95])
        if not ok:
            raise ValueError("could not encode map")
        return base64.b64encode(blob).decode("ascii")

    height, width = world.shape[:2]
    # The status strip at the bottom of the map may contain a player ID.
    visible = world[: int(height * 0.94)]
    payload = dict(data, map=encode(visible), mini=encode(nav.crop))
    template = Path(__file__).with_suffix(".html").read_text(encoding="utf-8")
    file.write_text(
        template.replace("__PAYLOAD__", json.dumps(payload, allow_nan=False)),
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--world", type=Path, required=True)
    parser.add_argument(
        "--mini", type=Path, required=True, help="Minimap crop or full HUD"
    )
    parser.add_argument("--area", type=Path, required=True, help="Memory file stem")
    parser.add_argument("--radius", type=float, default=100)
    parser.add_argument(
        "--to",
        type=float,
        nargs=2,
        metavar=("X", "Y"),
        help="Destination in original world image pixels",
    )
    parser.add_argument(
        "--out", type=Path, required=True, help="Private local output directory"
    )
    parser.add_argument(
        "--observe",
        type=Path,
        action="append",
        default=[],
        help="Next HUD, repeat in order for route A",
    )
    args = parser.parse_args()

    def read(file):
        if not file.is_file():
            raise ValueError("image unavailable")
        return cv2.imdecode(np.fromfile(file, dtype=np.uint8), cv2.IMREAD_COLOR)

    try:
        world = read(args.world)
        nav = Navigator(world, read(args.mini), args.area, args.radius)
        paths = nav.plans(args.to)
        data = summarize(nav, paths)
        data["observations"] = [
            nav.update(read(frame), paths[0][-1]) for frame in args.observe
        ]
        args.out.mkdir(parents=True, exist_ok=True)
        write_page(nav, world, data, args.out / "navigator.html")
        (args.out / "guidance.json").write_text(
            json.dumps(data, allow_nan=False, indent=2), encoding="utf-8"
        )
        print(
            json.dumps(
                dict(
                    state="preview",
                    routes=len(paths),
                    landmarks=nav.match.matches,
                    observations=data["observations"],
                )
            )
        )
    except (ValueError, KeyError, OSError, cv2.error) as exc:
        failure = json.dumps(dict(state="hold", reason=str(exc)))
        if args.out.is_dir():
            (args.out / "guidance.json").write_text(failure, encoding="utf-8")
        print(failure)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
