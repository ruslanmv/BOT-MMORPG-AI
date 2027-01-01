"""Calibrate the owner's Test 01 drawing against a clean map and a north-up minimap."""

from __future__ import annotations

import json
import math
from pathlib import Path

import cv2
import numpy as np

import trail_navigator as nav
from travel_camera import road_heading

TRACE = Path(__file__).parent / "routes" / "mondstadt_thousand_winds.json"

# A bright road, map label or waypoint can be brighter than the view cone.
# Compare corresponding terrain samples at the two zoom levels.
_angle = np.radians(np.arange(120) * 3)[:, None]
_radius = np.arange(23, 74)
_x = np.rint(np.sin(_angle) * _radius).astype(np.int32)
_y = np.rint(-np.cos(_angle) * _radius).astype(np.int32)


def cone_scores(crop, background, center, scale):
    observed = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)[96 + _y, 96 + _x].astype(float)
    terrain = cv2.remap(
        background,
        (_x * scale + center[0]).astype(np.float32),
        (_y * scale + center[1]).astype(np.float32),
        cv2.INTER_LINEAR,
    )
    valid = (terrain >= 45) & (terrain <= 200) & (observed < 230)
    if valid.mean() < 0.55:
        raise ValueError("insufficient clear terrain to measure camera")
    delta = observed - terrain
    floor = np.median(delta[valid])
    light = np.median(np.where(valid, delta - floor, 0), axis=1).clip(-6, 24)
    scores = np.roll(
        np.convolve(np.r_[light, light[:29]], np.ones(30) / 30, "valid"), 15
    )
    if scores.max() - np.median(scores) < 5:
        raise ValueError("view cone not confirmed")
    return scores - np.median(scores)


def fit(source, dest):
    """North-up scale and offset. Fit with rotation first to reject rotated maps."""
    sift = cv2.SIFT_create(contrastThreshold=0.01)
    a, da = sift.detectAndCompute(source, None)
    b, db = sift.detectAndCompute(dest, None)
    if da is None or db is None or len(db) < 2:
        raise ValueError("unreadable calibration map")
    pairs = [
        p
        for p, q in cv2.BFMatcher().knnMatch(da, db, k=2)
        if p.distance < 0.75 * q.distance
    ]
    if len(pairs) < 24:
        raise ValueError("not enough common landmarks")
    p = np.array([a[m.queryIdx].pt for m in pairs])
    q = np.array([b[m.trainIdx].pt for m in pairs])
    matrix, mask = cv2.estimateAffinePartial2D(p, q, ransacReprojThreshold=3)
    if matrix is None:
        raise ValueError("bad map geometry")
    keep = mask.ravel().astype(bool)
    scale = matrix[0, 0]
    if (
        keep.sum() < max(24, len(pairs) * 0.4)
        or min(p[keep].std(0)) < 14
        or not 0.5 < scale < 8
        or abs(matrix[1, 0]) > scale * 0.01
    ):
        raise ValueError("uncertain scale or north")
    offsets = q[keep] - scale * p[keep]
    center = np.median(offsets, axis=0)
    residual = float(np.mean(np.linalg.norm(offsets - center, axis=1)))
    if residual > 1.5:
        raise ValueError("landmarks disagree")
    return nav.Alignment(center, scale, int(keep.sum()), residual)


def densify(points, stops):
    """Interpolate to at most one minimap pixel per step. Preserve every vertex."""
    path = [tuple(points[0])]
    indices = [0]
    for a, b in zip(points, points[1:]):
        n = math.ceil(math.dist(a, b))
        if not n:
            raise ValueError("repeated vertex")
        path.extend(map(tuple, np.linspace(a, b, n + 1)[1:]))
        indices.append(len(path) - 1)
    return path, [indices[j] for j in stops]


def landmarks(image, transform, origin):
    k = 1 / transform.scale
    scaled = cv2.resize(image, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    gray = cv2.cvtColor(scaled, cv2.COLOR_BGR2GRAY)
    keys, des = cv2.SIFT_create(contrastThreshold=0.012).detectAndCompute(gray, None)
    center = (transform.center + 0.5) * k - 0.5
    xy = np.array([p.pt for p in keys]) - center + origin
    return nav.rg.Look(xy, des)


class TempleMap:
    """Two map references in the local memory frame, even beyond Route A."""

    project = nav.Navigator.project
    clear_segment = nav.Navigator.clear_segment

    def __init__(self, world, mini, drawing, area, end="B"):
        if any(im is None for im in (world, mini, drawing)):
            raise ValueError("missing map or minimap")
        trace = json.loads(TRACE.read_text(encoding="utf-8"))
        points = np.array(trace["points"])
        if drawing.shape[:2] != (491, 881):
            raise ValueError("need the original Test 01 drawing")
        ink = cv2.inRange(drawing, (0, 0, 180), (90, 90, 255))
        if not ink[points[:, 1], points[:, 0]].all():
            raise ValueError("red stroke does not agree with the saved trace")
        crop = nav.minimap(mini)
        self.keys = nav.memory.Localizer.load(area.with_suffix(".npz")).keys
        self.origin, _ = nav.locate(self.keys, crop)
        overlay = fit(drawing, world)
        self.match = fit(crop, world)
        ink_map = fit(crop, drawing)
        for ref in (self.match, ink_map):
            ref.center = ref.project([nav.CENTER, nav.CENTER])
        vertices = (overlay.project(points) - self.match.center) / self.match.scale
        independent = (points - ink_map.center) / ink_map.scale
        self.error = float(np.linalg.norm(vertices - independent, axis=1).max())
        if self.error > 2:
            raise ValueError("drawing and minimap disagree")
        self.scale = overlay.scale / self.match.scale
        self.inliers = [r.matches for r in (overlay, self.match, ink_map)]
        if end not in tuple("BCDEFGH"):
            raise ValueError("invalid temple endpoint")
        stops = trace["checkpoints"][: ord(end) - ord("A") + 1]
        self.path, self.stops = densify(vertices[: stops[-1] + 1] + self.origin, stops)
        self.ratio = np.array(
            [nav.bigmap.W / world.shape[1], nav.bigmap.H / world.shape[0]]
        )
        self.road, self.clear = nav.terrain(world)
        self.background = cv2.cvtColor(world, cv2.COLOR_BGR2GRAY)
        if not all(self.clear_segment(a, b) for a, b in zip(self.path, self.path[1:])):
            raise ValueError("unknown terrain or water on the drawing")
        self.lane = self.centerline()
        self.clean = landmarks(world, self.match, self.origin)
        self.marked = landmarks(drawing, ink_map, self.origin)
        self.recent = None
        if math.dist(self.fix(crop), self.origin) > 2:
            raise ValueError("saved walking area and world map disagree")
        self.recent = None

    def centerline(self):
        """Prefer the road interior within three pixels of the drawing."""
        dt = cv2.distanceTransform(self.road.astype(np.uint8), cv2.DIST_L2, 5)
        offsets = np.arange(-3, 3.01, 0.5)
        shifts = []
        for i, p in enumerate(self.path):
            yaw = math.radians(road_heading(self.path, i))
            samples = offsets[:, None] * np.array([math.cos(yaw), math.sin(yaw)])
            xy = (self.project(p + samples) * self.ratio).astype(np.float32)
            margin = cv2.remap(dt, xy[:, 0], xy[:, 1], cv2.INTER_LINEAR).ravel()
            best = int(np.argmax(margin - abs(offsets) * 0.4))
            shifts.append(samples[best])
        lane = []
        for i, p in enumerate(self.path):
            q = p + np.mean(shifts[max(0, i - 3) : i + 4], axis=0)
            if not self.clear_segment(p, q) or (
                lane and not self.clear_segment(lane[-1], q)
            ):
                q = p
            lane.append(tuple(q))
        return lane

    def fix(self, crop, prior=None):
        """Require clean terrain plus the drawing, saved area or a recent verified crop."""
        seen = nav.rg.look(crop, faint=True)

        def match(ref):
            xy, desc = ref.xy, ref.des
            if prior is not None:
                near = (np.abs(xy - prior) < 110).all(1)
                xy, desc = xy[near], desc[near]
            return nav.rg.match(seen, xy, desc)

        primary = match(self.clean)
        if primary is None or (prior is not None and math.dist(prior, primary.at) > 10):
            raise ValueError("lost clean map fix")
        pos = primary.at
        other = match(self.marked)
        if other is not None:
            if math.dist(pos, other.at) > 2:
                raise ValueError("conflicting map fixes")
            self.recent = seen, pos
            return pos
        if self.recent is not None:
            ref, at = self.recent
            if math.dist(pos, at) < 30:
                delta = nav.rg.match(seen, ref.xy, ref.des)
                if delta and math.dist(pos, at + delta.at) <= 2:
                    return pos
        saved, _ = nav.locate(self.keys, crop, pos)
        if math.dist(pos, saved) > 2:
            raise ValueError("saved and clean map fixes disagree")
        self.recent = seen, pos
        return pos

    def heading_scores(self, crop, pos):
        return cone_scores(
            crop, self.background, self.project([pos])[0], self.match.scale
        )

    def approach(self, start, trail):
        """Stay on the recorded approach until the short dry link to A."""
        j = min(range(len(self.lane)), key=lambda k: math.dist(start, self.lane[k]))
        if (
            j > 0
            and math.dist(start, self.lane[j]) <= 4
            and self.clear_segment(start, self.lane[j])
        ):
            return self.lane[j::-1]

        def closest(p):
            return min(range(len(trail)), key=lambda i: math.dist(p, trail[i]))

        i, j = closest(start), closest(self.lane[0])
        if math.dist(start, trail[i]) > 4 or math.dist(trail[j], self.lane[0]) > 9:
            raise ValueError("no short link to A")
        line = trail[i : j + 1] if i <= j else trail[j : i + 1][::-1]
        if any(math.dist(a, b) > 2 for a, b in zip(line, line[1:])):
            raise ValueError("gap in recorded approach")
        if math.dist(line[-1], self.lane[0]) > 0:
            line = [*line, self.lane[0]]
        if not all(self.clear_segment(a, b) for a, b in zip([start, *line], line)):
            raise ValueError("blocked approach to A")
        return densify(line, [0, len(line) - 1])[0]
