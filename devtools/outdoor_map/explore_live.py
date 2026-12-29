"""A first, careful explorer for a real game window (development only): short steps on the compass, roads and new
places first, water never, a stop at the first sign of trouble. It needs the administrator helper (pc_control/host.py),
the owner's switch for that game, a confirmed calibration, and the camera facing north (W = north, D = east, ...).

    python devtools/outdoor_map/explore_live.py --calibration <calibration.json> --steps 20 --out <folder>

Every step: a full picture (kept only as crops), where am I on the minimap (matching against the last picture), how much
health, is the picture still normal walking (skill keys visible, not swimming, no menu). One continuous picture stream (live_record.Stream) gives every picture and the recording for the map. Positions are minimap pixels from the start. It writes
steps.jsonl and a picture of the path. Rules: single player only; if the game ignores the keys or anything is unusual, stop.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE),
    str(HERE.parent / "pc_control"),
    str(HERE.parent / "survival"),
]
import calibrate  # noqa: E402
import detect  # noqa: E402
import leave  # noqa: E402
import memory  # noqa: E402
import register as rg  # noqa: E402
from camera import COUNTS_PER_DEGREE  # noqa: E402

# the keys that walk a way relative to where the camera looks (0 = straight ahead, 90 = to the right)
WAYS = {
    0: "w",
    45: "w+d",
    90: "d",
    135: "s+d",
    180: "s",
    225: "s+a",
    270: "a",
    315: "w+a",
}


_DISC = np.zeros((192, 192), bool)
_DISC[np.hypot(*np.mgrid[-96:96, -96:96] + 0.5) <= 80] = (
    True  # inside the minimap only, never its border or the sky
)
_ARROW = (
    np.hypot(*np.mgrid[-96:96, -96:96] + 0.5) < 17
)  # the player's own cyan arrow is not water


def colours(crop):
    """Road and water on the minimap. Measured 2026-12-27 on Genshin's minimap: a road has hue 27-33 (median 31), while
    plain land AND the camera's light view cone have hue 35-38; the old rule (pale and bright) took the cone for a road,
    so the explorer saw "road ahead" wherever the camera looked and walked into cliffs."""
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV).astype(int)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    water = (h > 85) & (h < 112) & (s > 70) & _DISC & ~_ARROW
    road = (h >= 15) & (h <= 33) & (s >= 20) & (s <= 125) & (v > 120) & _DISC
    return road, water


def look_ahead(crop, way, near=14, far=60):
    """Shares of road and water along one compass way on the minimap (north up)."""
    road, water = colours(crop)
    a = math.radians(way)
    rs = np.arange(near, far, 2)
    xs, ys = (96 + rs * math.sin(a)).astype(int), (96 - rs * math.cos(a)).astype(int)
    pad = [(dx, dy) for dx in (-3, 0, 3) for dy in (-3, 0, 3)]
    r = np.mean([road[ys + dy, xs + dx].mean() for dx, dy in pad])
    wt = np.mean(
        [water[ys + dy, xs + dx][: len(rs) // 2].mean() for dx, dy in pad]
    )  # water close by counts most
    return float(r), float(wt)


def road_way(crop, avoid=(), near=10, far=75, wide=40):
    """The compass way (degrees) to the nearest road pixel on the minimap, not within ``wide`` degrees of a way to avoid.
    None when no road is in sight."""
    road, water = colours(crop)
    ys, xs = np.nonzero(road & ~water)
    dx, dy = xs - 96.0, ys - 96.0
    d = np.hypot(dx, dy)
    keep = (d >= near) & (d <= far)
    if not keep.any():
        return None
    ways = (np.degrees(np.arctan2(dx[keep], -dy[keep])) % 360).round()
    for i in np.argsort(d[keep]):
        w = int(ways[i])
        if all(abs((w - v + 180) % 360 - 180) > wide for v in avoid):
            return w
    return None


ARROW_PX = 12.0  # the player's arrow in the middle of the small map covers about this much


def road_step(crop, pos, visited, avoid=(), ahead=25.0, novel=15.0, *, max_join=None, keep=None, along=False):  # fmt: skip
    """Follow the road on the minimap to the part of it that leads furthest from everywhere visited.

    Walks along the road pixels themselves (a path through the road mask), not a straight line across cliffs: a road is
    walkable by design. Returns ``(waypoint, target)`` in map pixels, or None when no road is in sight or every road end in
    sight is known already. ``waypoint`` is about ``ahead`` pixels along the road (the nearest road pixel first, while the
    character is not on the road yet). 2026-12-27: runs boxed in between a lake and cliffs found 2 new squares a minute
    while a road out of the area was always on the minimap."""
    from collections import deque

    road, water = colours(crop)
    mask = road & ~water
    mask = (
        cv2.dilate(mask.astype(np.uint8), np.ones((3, 3), np.uint8)) > 0
    )  # join the dashes of a thin road
    h, w = mask.shape
    yy, xx = np.mgrid[0:h, 0:w]
    rad = np.hypot(xx - 96.0, yy - 96.0)
    mask &= (rad <= 80) & ~water  # dilation must not bridge a narrow stream
    ys, xs = np.nonzero(mask)
    if len(xs) < 20:
        return None
    k = int(np.argmin(np.hypot(xs - 96.0, ys - 96.0)))
    start = (int(ys[k]), int(xs[k]))
    seen = mask
    if max_join is not None and rad[start] > max_join:
        return None
    if along and rad[start] <= ARROW_PX + 2:
        # her own arrow lies on the path and cuts it in two: without this she turned back whenever the other half was nearer
        mask, start = mask | (rad <= ARROW_PX), (96, 96)
    dist = np.full(mask.shape, -1, np.int32)
    parent = {}
    dist[start] = 0
    q = deque([start])
    while q:
        y, x = q.popleft()
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            n = (y + dy, x + dx)
            if 0 <= n[0] < h and 0 <= n[1] < w and mask[n] and dist[n] < 0:
                dist[n] = dist[y, x] + 1
                parent[n] = (y, x)
                q.append(n)
    pos = np.asarray(pos, float)
    vis = np.asarray(visited, float).reshape(-1, 2)
    best = None
    ends = np.nonzero((dist >= 30) & (rad >= 45))
    for y, x in zip(*ends):
        pt = pos + (x - 96.0, y - 96.0)
        if any(np.hypot(*(pt - np.asarray(a, float))) < 25 for a in avoid):
            continue
        gap = float(np.min(np.linalg.norm(vis - pt, axis=1))) if len(vis) else 99.0
        score = min(gap, 80.0) + 0.05 * dist[y, x]
        if keep is not None and np.hypot(*(pt - keep)) < 25:
            score += 40.0  # stay with the end chosen before: at a crossing she changed her mind at every look
        if best is None or score > best[0]:
            best = (score, gap, (int(y), int(x)))
    if best is None or best[1] < novel:
        return None
    node = best[2]
    path = [node]
    while node != start:
        node = parent[node]
        path.append(node)
    path.reverse()  # from the nearest road pixel to the end
    if np.hypot(start[1] - 96.0, start[0] - 96.0) > 8:
        way = start  # not on the road yet: go to it first
    else:
        way = path[min(len(path) - 1, int(ahead))]
    if along:
        # the middle of the path near there: along its edge she met the rocks beside it
        inside = cv2.distanceTransform(seen.astype(np.uint8), cv2.DIST_L2, 3)
        y0, x0 = max(0, way[0] - 5), max(0, way[1] - 5)
        part = inside[y0 : way[0] + 6, x0 : way[1] + 6]
        dy, dx = np.unravel_index(int(np.argmax(part)), part.shape)
        way = (y0 + int(dy), x0 + int(dx))
    tgt = best[2]
    return pos + (way[1] - 96.0, way[0] - 96.0), pos + (tgt[1] - 96.0, tgt[0] - 96.0)


def path_step(crop, pos, visited, avoid=(), keep=None):
    """``road_step`` for walking along a path all the time: only a path close by, a short piece ahead so that she keeps to its bends,
    and never across water to reach it."""
    step = road_step(crop, pos, visited, avoid, ahead=16.0, max_join=24, keep=keep, along=True)
    if step is None:
        return None
    dx, dy = step[0] - pos
    _, water = colours(crop)
    xs, ys = np.rint(np.linspace((96, 96), (96 + dx, 96 + dy), 32)).astype(int).T
    return None if water[ys, xs].any() else step


def early_road(crop, pos, visited, avoid, last_way):
    """A local bearing for the practice trial. The frontier remains the goal."""
    step = road_step(crop, pos, visited, avoid, max_join=24)
    if step is None:
        return None
    dx, dy = step[0] - pos
    angle = math.degrees(math.atan2(dx, -dy)) % 360
    # A rotating player icon can swap the apparent ends of the same road.
    if last_way is not None and abs((angle - last_way + 180) % 360 - 180) >= 135:
        return None
    # A dry road can still lie across water. Check the join as well.
    _, water = colours(crop)
    xs, ys = np.rint(np.linspace((96, 96), (96 + dx, 96 + dy), 32)).astype(int).T
    if water[ys, xs].any():
        return None
    return angle


def frontier(crop, pos, visited, avoid=(), rings=(45, 60, 75), far_first=False, closed=None):  # fmt: skip
    """A far target the character can walk to: a land point on the minimap, reached by a straight line that crosses no
    water, far from everywhere visited, a road preferred. ``avoid``: targets given up earlier (20 pixels around them).
    In map pixels (the frame of ``pos``), or None. (2026-12-27: road pixels alone gave targets beyond a lake, and no
    target at all where no road reached the edge.)"""
    road, water = colours(crop)
    vis = np.asarray(visited, float)
    pos = np.asarray(pos, float)
    best = far_best = None
    for r in rings:
        for deg in range(0, 360, 10):
            a = math.radians(deg)
            x, y = 96 + r * math.sin(a), 96 - r * math.cos(a)
            line = [
                (int(96 + k * (x - 96)), int(96 + k * (y - 96)))
                for k in np.linspace(0.15, 1.0, 12)
            ]
            if any(water[yy, xx] for xx, yy in line):
                continue  # water on the way: not reachable by walking straight
            pt = pos + (x - 96, y - 96)
            if closed and closed(pos, pt):
                continue  # a wall she knows is on the way (dead_ends.py)
            if any(np.linalg.norm(pt - np.asarray(q)) < 20 for q in avoid):
                continue
            gap = float(np.min(np.linalg.norm(vis - pt, axis=1)))
            on_road = bool(
                road[
                    max(0, int(y) - 3) : int(y) + 4, max(0, int(x) - 3) : int(x) + 4
                ].any()
            )
            # Everything in sight may be known already (2026-12-27: a run boxed in by cliffs and a lake found 2.5 new
            # squares a minute). Then judge each clear way by a point far beyond the minimap: the way that leads furthest
            # from everything visited wins, and the target is placed out there.
            far = pos + (np.array([x - 96, y - 96]) / r) * 200
            far_gap = float(np.min(np.linalg.norm(vis - far, axis=1)))
            score = min(gap, 80.0) + 15.0 * on_road
            if best is None or score > best[0]:
                best = (score, pt, far_gap, far)
            given_up = any(np.hypot(*(far - np.asarray(q, float))) < 60 for q in avoid)
            if not given_up and (far_best is None or far_gap > far_best[0]):
                far_best = (far_gap, far)
    if best is None:
        return None
    if far_first and far_best is not None:  # boxed in: always the far way
        return far_best[1]
    if (
        best[0] < 25 + 15 and far_best is not None and far_best[0] > 60
    ):  # nothing new near: head for far new ground
        return far_best[1]
    return best[1]


DIGIT_GAP = 0.03  # of the bar's width: one stroke of a digit with its outline


def health(full, cal):
    box = cal.boxes(full).get("health")
    if box is None or box.size == 0 or box.shape[0] < 3:
        return None
    hsv = cv2.cvtColor(box, cv2.COLOR_BGR2HSV)
    lime = (
        (hsv[..., 0] > 28)
        & (hsv[..., 0] < 45)
        & (hsv[..., 1] > 150)
        & (hsv[..., 2] > 180)
    )
    # Below about a third the bar turns red (2026-12-27: a red bar read as "not seen" let a run go on while the character
    # was losing health in a fight and fell).
    red = (
        ((hsv[..., 0] <= 12) | (hsv[..., 0] >= 170))
        & (hsv[..., 1] > 70)
        & (hsv[..., 2] > 140)
    )
    # Read a left-aligned strip above/below the digits. A detached mark at
    # the far end used to turn a nearly empty bar into a full one.
    # White digits are printed on the bar and cut it. A gap is bridged when it is as narrow as a stroke or full of digits; when
    # much more green or red lies behind any other gap, the reading is unknown, never a number that would hide a loss later.
    width = box.shape[1]
    bridge = max(2, round(DIGIT_GAP * width))
    white = ((hsv[..., 1] < 60) & (hsv[..., 2] > 190)).any(0).astype(np.uint8)
    digits = cv2.dilate(white[None], np.ones((1, bridge | 1), np.uint8))[0] > 0
    for mask, limit, more in ((red, 1 / 3, lime | red), (lime, 1.0, lime)):
        cols = np.flatnonzero(mask[[1, 2, -3, -2]].any(0))
        if not len(cols) or cols[0] > max(2, width // 50):
            continue
        gaps = [
            i
            for i in np.flatnonzero(np.diff(cols) > bridge + 1)
            if not digits[cols[i] + 1 : cols[i + 1]].all()
        ]
        end = int(gaps[0]) if len(gaps) else len(cols) - 1
        # A detached speck can cross a decision threshold even when the gap
        # is shorter than one digit. Short fill inside text needs support
        # from several pixels, especially on 9-pixel-high bars.
        breaks = np.flatnonzero(np.diff(cols[: end + 1]) > 1)
        if len(breaks) and end - breaks[-1] <= bridge:
            prev = int(breaks[-1])
            gap = slice(cols[prev] + 1, cols[prev + 1])
            if (
                gap.stop - gap.start > bridge
                or not digits[gap].all()
                or np.count_nonzero(mask[:, cols[prev + 1 : end + 1]]) < 3
            ):
                end = prev
        if end == 0:
            continue
        if mask is red and np.count_nonzero(lime[[1, 2, -3, -2]].any(0)) >= max(
            10, width // 30
        ):
            # A red bar has no green at all. Red specks next to a green bar are the ground behind the round ends or a
            # flash (2026-12-27: sunset on red rock, and a full green bar saved as "low health" with 1-2 red pixels at
            # its left end, both read as unknown and stopping the run). Then the green pass decides.
            continue
        share = (int(cols[end]) + 1) / width
        if np.count_nonzero((more[[1, 2, -3, -2]].any(0))[cols[end] + 1 :]) > 0.1 * width:  # fmt: skip
            return None
        # A red flash across the entire box cannot establish good health.
        return round(share, 3) if share <= limit else None
    return None


def first_health_frame(stream, cal, full, looks: int = 5, sleep=time.sleep):
    """Keep the map, walking reference and health from the same observation."""
    hp = health(full, cal)
    for _ in range(looks):
        if hp is not None:
            break
        sleep(0.25)
        full = stream.latest()
        hp = health(full, cal)
    return full, hp


def first_health(stream, cal, full, looks: int = 5, sleep=time.sleep):
    return first_health_frame(stream, cal, full, looks, sleep)[1]


def switched_by_itself(before, now, jump=0.2) -> bool:
    """The health bar shows much more than before though nobody healed: the game put another character in front, which it
    does when the one in front falls (2026-12-27: Keqing fell from a rock wall and Jean took over; the run went on).
    Healing sets ``before`` anew, so a heal never counts."""
    return before is not None and now is not None and now > before + jump


HEALTH_FLOOR = 0.3


def recovery_stop(before, hp) -> str:
    """Recheck each new frame before trying another movement during recovery."""
    if hp is None:
        return "health cannot be read"
    if hp < HEALTH_FLOOR:
        return f"health is low ({hp}): heal before exploring on"
    if hp < before - 0.05:
        return f"health went down ({before} -> {hp}): an enemy?"
    if switched_by_itself(before, hp):
        return "health jumped up without healing: possible character switch"
    return ""


def normal(full, ref) -> float:
    """How much the corner with the skill keys looks like plain walking (1 = the same)."""
    h, w = full.shape[:2]
    a = cv2.cvtColor(
        full[int(h * 0.86) : int(h * 0.99), int(w * 0.86) : int(w * 0.99)],
        cv2.COLOR_BGR2GRAY,
    )
    return float(cv2.matchTemplate(a, ref, cv2.TM_CCOEFF_NORMED).max())


class Hud:
    """The walking screen's skill corner, as it looked while the character was surely walking. The corner changes with
    skill cooldowns and with the character in front (2026-12-27: after a heal Barbara's greyed-out skills made a finished
    rock escape look like climbing, and the run stopped). So every look taken while walking is surely going on is learned,
    and a picture counts as walking when it is like any of the last few learned looks."""

    def __init__(self, first_ref, keep: int = 8):
        self.refs, self.keep, self.maybe = [first_ref], keep, None
        self.last_frame = None

    @staticmethod
    def corner(full):
        h, w = full.shape[:2]
        return cv2.cvtColor(
            full[int(h * 0.88) : int(h * 0.97), int(w * 0.88) : int(w * 0.97)],
            cv2.COLOR_BGR2GRAY,
        )

    def score(self, full) -> float:
        return max(normal(full, r) for r in self.refs)

    def learn(self, full, *, frame=None) -> None:
        """Two alike looks in a row: a half-faded picture on the way to climbing or swimming must not count as walking later.
        The first look is always kept."""
        c, before = self.corner(full), self.maybe
        # A skipped look (lost place, hidden bar, recovery) breaks the pair.
        if frame is not None and self.last_frame != frame - 1:
            before = None
        self.last_frame = frame
        # A flat template can score 1.0 against unrelated pictures in OpenCV.
        self.maybe = c if c.std() >= 5 else None

        def alike(r):
            return float(cv2.matchTemplate(c, r, cv2.TM_CCOEFF_NORMED).max())

        if before is None or self.maybe is None or alike(before) < 0.9:
            return
        if max(alike(r) for r in self.refs) < 0.95:
            self.refs = [self.refs[0]] + (self.refs[1:] + [c])[1 - self.keep :]


def like_walking(full, ref) -> float:
    """``ref``: one picture of the corner, or the ``Hud`` that learns."""
    return ref.score(full) if isinstance(ref, Hud) else normal(full, ref)


def heading_scores(crop) -> np.ndarray:
    """How bright the view cone would be for each camera direction: 120 numbers, 3 degrees apart, the first for north."""
    g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).astype(np.float32)
    vals = []
    for a in np.radians(np.arange(0, 360, 3)):
        rs = np.arange(22, 78, 2)
        vals.append(
            g[
                (96 - rs * np.cos(a)).astype(int), (96 + rs * np.sin(a)).astype(int)
            ].mean()
        )
    v = np.array(vals) - np.median(vals)
    s = np.convolve(
        np.r_[v, v[:29]], np.ones(30) / 30, "valid"
    )  # a window 90 degrees wide
    return np.roll(s, 15)


def heading(crop) -> int:
    """Where the camera looks, from the bright view cone on a north-up minimap: degrees from north, clockwise.
    Measured 2026-12-27 in Genshin Impact: 400 mouse counts turn the camera about 30 degrees (0.07-0.09 per count)."""
    return int(np.argmax(heading_scores(crop))) * 3


def face_north(cal, tmp, tries=6, per_degree=COUNTS_PER_DEGREE) -> int:
    """Turn the camera until it looks north (within 12 degrees), so W walks north. Returns the last heading."""
    from host import send

    for _ in range(tries):
        off = (heading(cal.crop(shot(tmp))) + 180) % 360 - 180
        if abs(off) <= 12:
            return off
        send(
            "mouse",
            dx=int(max(-1600, min(1600, -off * per_degree))),
            dy=0,
            why="face north",
        )
        time.sleep(0.6)
    return off


def shot(path):
    from host import send

    r = send("screenshot", out=str(path), width=1920)
    if not r.get("ok"):
        raise SystemExit(f"no picture: {r}")
    return cv2.imread(str(path))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--calibration", required=True)
    ap.add_argument("--steps", type=int, default=20)
    ap.add_argument("--hold", type=float, default=1.5)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--exe", default="GenshinImpact.exe")
    ap.add_argument(
        "--memory",
        help="a place to keep what was learned between runs (without a suffix)",
    )
    ap.add_argument(
        "--state",
        type=Path,
        help="only read one picture (saved here) and print what it shows",
    )
    a = ap.parse_args(argv)
    cal = calibrate.Calibration.load(a.calibration)
    cal.need_confirmed()
    if a.state:
        full = shot(a.state)
        crop = cal.crop(full)
        ways = {
            str(w): dict(
                zip(("road", "water"), (round(v, 2) for v in look_ahead(crop, w)))
            )
            for w in WAYS
        }
        print(
            json.dumps(
                {"camera_deg": heading(crop), "health": health(full, cal), "ways": ways}
            )
        )
        return 0
    if a.out is None:
        raise SystemExit("--out is needed to explore")
    a.out.mkdir(parents=True, exist_ok=True)
    print(
        json.dumps({"camera_off_north": face_north(cal, a.out / "now.png")}), flush=True
    )
    return explore(a, cal)


def escape_way(crop, tried) -> int:
    """Where to leave a rock: the nearest road not towards a way already tried; straight back only when no road is in
    sight. (2026-12-27: ``road_way(...) or back`` treated a valid 0 degrees, north, as "no road".)"""
    w = road_way(crop, avoid=tried)
    return w if w is not None else (tried[-1] + 180) % 360


DOUBT = 10.0  # more than turning back costs (rocky/README.md, 2026-12-28); new ground counts 2.0, going straight on 0.6


def choose(
    crop,
    pos,
    cov: memory.Coverage,
    cam: int,
    last_way,
    aim,
    stuck: dict,
    walls,
    boxed: bool = False,
    doubt=(),
    room=None,
    road_hint=None,
    follow=False,
) -> tuple | None:
    """The best compass way and its keys, or None when every way has water close by. ``boxed``: nothing new for a while,
    so roads and the far aim count three times as much (2026-12-27: walking 450 pixels over known ground between a lake
    and cliffs found 2 new squares a minute; roads lead out of such places). ``doubt``: ways the picture calls closed
    (outdoor_obstacles/advice.py). Each costs more than turning back: another way wins, none is ever
    forbidden, and water, walls and "stuck" stay as they are.
    ``follow``: a drawn route (route.py): the aim decides, new ground and roads count nothing; water and walls stay as they are.
    ``room``: gets the ways without water and gives back those that keep away from enemies (chase/berth.py)."""
    road_w, aim_w = (6.0, 4.5) if boxed else (2.0, 1.5)
    if follow:
        road_w, aim_w = 0.0, 6.0
    wall_w = (
        3.0 if boxed or follow else 1.0
    )  # known walls grow with them, or it walks into the same wall where it is boxed in
    best = None
    ways = WAYS
    if room:
        ways = room([w for w in WAYS if look_ahead(crop, w)[1] <= 0.2])
    for way in ways:
        road, water = look_ahead(crop, way)
        if water > 0.2:
            continue  # never towards water; another way may still be fine
        ahead = (
            np.asarray(pos, float)
            + np.array([math.sin(math.radians(way)), -math.cos(math.radians(way))]) * 30
        )
        new = (
            1.0 if not follow and tuple(ahead // cov.cell) not in cov.cells else 0.0
        )  # unexplored square 30 pixels ahead
        turn = abs((way - last_way + 180) % 360 - 180) if last_way is not None else 0
        keep = (
            0.6 if turn == 0 else (-4.0 if turn >= 135 and not follow else 0.0)
        )  # keep going; never straight back (it swung 90/270)
        toward = aim_w * math.cos(math.radians(way - aim)) if aim is not None else 0.0
        # on a drawn route the plan around rocks (route.py) already keeps clear: only straight into the wall is shut
        blocked = walls.blocked(pos, way, 25.0) if follow else walls.blocked(pos, way)
        bonus = 0.0
        if (
            road_hint is not None
            and not boxed
            and new
            and water == 0
            and not blocked
            and not stuck.get(way)
            and way not in doubt
        ):
            # Worth less than a new cell. Never reward a risky direction.
            bonus = 1.5 * max(0.0, math.cos(math.radians(way - road_hint))) ** 4
        score = (
            road * road_w
            + bonus
            + 2.0 * new
            + keep
            + toward
            - water * 6
            - wall_w * (stuck.get(way, 0) + 5 * blocked)
            - DOUBT * (way in doubt)
            # "perhaps a wall" must never send her where she fell or met an enemy: that is worse than any doubt
            - (2 * DOUBT if doubt and walls.danger(pos, way) else 0.0)
        )
        if best is None or score > best[0]:
            best = (
                score,
                way,
                WAYS[round(((way - cam) % 360) / 45) * 45 % 360],
                road,
                water,
            )
    return best


def step_seconds(base: float, road: float, far_water: float, was_stuck: bool) -> float:
    """How long to walk before looking again. Measured 2026-12-27: walking moves the minimap about 2 pixels a second and
    each look costs about 0.8 s, so short steps waste most of the time; walk long when no water is in sight at all."""
    if was_stuck or far_water > 0.05:
        return base
    return 4.0 if far_water == 0 else 2 * base


class Guard:
    """Looks at every new picture while the character walks and says why to let go of the keys, or nothing. Health and the
    walking keys must look wrong on two pictures in a row (one flash is not a fight); water close by counts at once.
    ``ref=None``: the walking keys are not judged (leaving a rock starts while climbing, when they are not shown)."""

    def __init__(self, stream, cal, way: int, ref, hp0):
        self.stream, self.cal, self.way, self.ref, self.hp0 = stream, cal, way, ref, hp0
        self.bad = ""

    def judge(self, full) -> str:
        hp = health(full, self.cal)
        if look_ahead(self.cal.crop(full), self.way)[1] > 0.2:
            return "water close by"
        now = ""
        if hp is not None and self.hp0 and hp < self.hp0 - 0.05:
            now = "health went down"
        elif hp is None and self.hp0:
            now = "health cannot be read"
        elif self.ref is not None and like_walking(full, self.ref) < 0.55:
            now = "not walking any more"
        sure, self.bad = bool(now) and now == self.bad, now
        return now if sure else ""

    def __call__(self) -> str:
        return self.judge(self.stream.latest(timeout=1.0))


def open_map(where, first, cov, walls) -> tuple:
    """The map of earlier runs, when this place is found in one of them; else a new one, and no old map is ever overwritten.
    Fills ``cov`` and ``walls``. Both explorers start here."""
    visited, known, history, starts = [np.zeros(2)], "new", [], []
    mem = Path(where) if where else None
    loc = None
    for f in memory.areas(mem) if mem else []:
        # go on in the frame of earlier runs, if this place is found in one of their maps
        loc = memory.Localizer.load(f)
        loc.pos = loc.keys[-1][1]
        at = loc.locate(first, wide=True)
        if at is not None:
            mem = f.with_suffix("")
            old, old_walls = memory.load_state(f.with_suffix(".json"))
            starts = memory.load_starts(f.with_suffix(".json"))
            for i, (p, q) in enumerate(zip(old, old[1:])):
                if (
                    i + 1 not in starts
                ):  # from the end of one run to the start of the next nobody walked
                    cov.walk(p, q)
            bumps = memory.load_bumps(f.with_suffix(".json"))
            for i, (p, wy) in enumerate(old_walls):
                walls.add(p, wy, i in bumps)
            history = (
                old  # the paths of earlier runs: kept, and saved again with this one
            )
            visited, known = (
                [at],
                f"found in the memory of earlier runs ({len(cov.cells)} squares known)",
            )
            break
        loc = None
    if loc is None:
        loc = memory.Localizer(first)
        if mem and memory.areas(mem):
            mem, known = memory.new_area(mem), "not found in the memory: a new map, the old one is kept"  # fmt: skip
    return loc, mem, visited, history, starts, known


def save_map(mem, loc, visited, history, starts, walls) -> None:
    if mem:
        mem.parent.mkdir(parents=True, exist_ok=True)
        loc.save(mem.with_suffix(".npz"))
        memory.save_state(mem.with_suffix(".json"), history + visited, walls.walls, starts + [len(history)], walls.bumps)  # fmt: skip


def explore(a, cal) -> int:
    from host import send

    import live_record

    t_start = time.perf_counter()
    stream = live_record.Stream(a.exe, cal)
    full, hp0 = first_health_frame(stream, cal, stream.latest())
    if hp0 is None:
        stream.close()
        raise SystemExit(
            "the health bar cannot be read: heal, or check the calibration, then start again"
        )
    if hp0 < HEALTH_FLOOR:
        stream.close()
        raise SystemExit(recovery_stop(hp0, hp0))
    ref = Hud.corner(full)
    if ref.std() < 5:
        stream.close()
        raise SystemExit("cannot verify the walking screen at startup")
    first = rg.look(cal.crop(full))
    cov, loops, walls = memory.Coverage(), memory.Loops(), detect.Blocked()
    loc, mem, visited, history, starts, known = open_map(a.memory, first, cov, walls)
    start_cells = len(cov.cells)
    print(json.dumps({"memory": known}), flush=True)
    pos = visited[-1].copy()
    stuck, log, recoveries, ms = {}, a.out / "steps.jsonl", [], []
    why_stop, last_way, target, target_age, target_dist, given_up = (
        "all steps done",
        None,
        None,
        0,
        math.inf,
        [],
    )
    climbs_to_target = lost_steps = 0
    compass = memory.Compass()
    for step in range(a.steps):
        t0 = time.perf_counter()
        crop = cal.crop(full)
        read, fix = (
            heading(crop),
            compass.fix(),
        )  # read every step: the camera turns by itself while walking sideways
        cam = (read + fix) % 360
        # a target that does not come closer in 4 steps is given up and avoided for a while (it was behind water or rock)
        if (
            target is not None and target_age % 4 == 0
        ):  # compared with 4 steps ago (2026-12-27: it was with the last step)
            now = float(np.hypot(*(target - pos)))
            if now > target_dist - 4:
                given_up, target = (given_up + [target])[-12:], None
            target_dist = now
        if target is None or np.hypot(*(target - pos)) < 15 or target_age >= 12:
            target, target_age = frontier(crop, pos, history + visited, given_up), 0
            climbs_to_target = 0
            target_dist = (
                math.inf if target is None else float(np.hypot(*(target - pos)))
            )
        target_age += 1
        aim = (
            None
            if target is None
            else math.degrees(math.atan2(target[0] - pos[0], -(target[1] - pos[1])))
            % 360
        )
        best = choose(crop, pos, cov, cam, last_way, aim, stuck, walls)
        if best is None:
            why_stop = "water close by on every way"
            break
        score, way, keys, road, water = best
        last_way = way
        far_water = look_ahead(crop, way, 14, 85)[1]
        hold = step_seconds(a.hold, road, far_water, stuck.get(way, 0) > 0)
        ms.append((time.perf_counter() - t0) * 1000)
        r = send("hold", keys=keys, seconds=hold, why=f"explore: walk {way} degrees",
                 watch=Guard(stream, cal, way, ref, hp0))  # fmt: skip
        hold = float(r.get("seconds", hold))  # shorter when the keys were let go early
        if not r.get("ok"):
            why_stop = f"the helper refused: {r.get('error')}"
            break
        time.sleep(0.4)
        before, full = full, stream.latest()
        t1 = time.perf_counter()
        hp, ok = health(full, cal), normal(full, ref)
        if hp is None:  # wait out one flash without walking
            full = stream.latest()
            hp, ok = health(full, cal), normal(full, ref)
        at = loc.locate(rg.look(cal.crop(full)))
        moved = went = None
        if at is not None:
            moved = float(np.hypot(*(at - pos)))
            went = (
                round(math.degrees(math.atan2(at[0] - pos[0], -(at[1] - pos[1]))) % 360)
                if moved > 1.5
                else None
            )
        seen_step = detect.judge_step(
            moved, hold, cv2.resize(before, (160, 90)), cv2.resize(full, (160, 90))
        )
        if went is not None and moved > 2.5 and not seen_step["stuck"] and not r.get("let_go"):  # fmt: skip
            compass.add(next(k for k, v in WAYS.items() if v == keys), read, went)
        if r.get("let_go") and hold < 1.0:  # hardly walked: says nothing about a wall
            seen_step |= {"stuck": False, "wall": False}
        stuck[way] = stuck.get(way, 0) + 1.5 if seen_step["stuck"] else 0
        if seen_step["wall"]:
            walls.add(pos, way)
        new_cells = 0
        if at is not None:
            new_cells = cov.walk(pos, at)
            pos = at
        visited.append(pos.copy())
        looping = loops.add(new_cells)
        if looping:  # going in circles: a new far target, away from everything known
            if target is not None:  # and not the same one again
                given_up = (given_up + [target])[-12:]
            target = None
            for wy in list(stuck):
                stuck[wy] = 0
        ms[-1] += (time.perf_counter() - t1) * 1000
        row = {"step": step, "way": way, "camera": read, "camera_fix": fix, "keys": keys, "went": went, "road": round(road, 2), "water": round(water, 2),
               "moved_px": None if moved is None else round(moved, 2), "at": [round(float(pos[0]), 1), round(float(pos[1]), 1)],
               "new_squares": new_cells, "squares": len(cov.cells), "loop": looping, "health": hp, "walking_hud": round(ok, 2),
               "target": None if target is None else [round(float(v), 1) for v in target], "detect": seen_step["why"], "let_go": r.get("let_go", "")}  # fmt: skip
        with log.open("a") as f:
            f.write(json.dumps(row) + "\n")
        print(json.dumps(row), flush=True)
        if alarm := recovery_stop(hp0, hp):
            why_stop = alarm
            break
        if at is None and ok >= 0.55 and lost_steps < 3:
            # one bad picture is not the end (2026-12-27): look again; then one short step back onto ground seen before
            lost_steps += 1
            for back in (False, True):
                if back:
                    out = (way + 180) % 360
                    if look_ahead(cal.crop(full), out)[1] > 0.2:
                        break  # never back into water
                    r = send("hold", keys=WAYS[round(((out - heading(cal.crop(full)) - compass.fix()) % 360) / 45) * 45 % 360],
                             seconds=min(hold, 1.5), why="explore: a step back to known ground",
                             watch=Guard(stream, cal, out, ref, hp0))  # fmt: skip
                    if not r.get("ok"):
                        break
                time.sleep(0.4)
                full = stream.latest()
                if alarm := recovery_stop(hp0, health(full, cal)):
                    break
                if normal(full, ref) < 0.55:
                    break
                at = loc.locate(rg.look(cal.crop(full)), wide=back)
                if at is not None:
                    break
            recoveries.append(at is not None)
            if alarm:
                why_stop = alarm
                break
            if at is not None:
                cov.walk(pos, at)
                pos = at
                visited.append(pos.copy())
                continue
        if at is None:
            why_stop = "the minimap could not be matched: lost"
            break
        if ok < 0.55:
            cv2.imwrite(
                str(a.out / f"not_walking_{step:03d}.jpg"), cv2.resize(full, (640, 360))
            )  # to check the alarm (local only)
            # Most often a rock: the character started to climb. Let go and leave towards the nearest road, never towards
            # the rock; up to three tries. Then find the place again from the pictures (2026-12-27: the place used to be
            # reset to where the climb began, losing the way walked while leaving).
            tried, left, climbed_at = [way], False, pos.copy()
            for _ in range(3):
                send("key", name="x", why="explore: let go (climbing?)")
                time.sleep(1.0)
                full = stream.latest()
                if alarm := recovery_stop(hp0, health(full, cal)):
                    break
                crop = cal.crop(full)
                out = escape_way(crop, tried)
                tried.append(out)
                send("hold", keys=WAYS[round(((out - heading(crop) - compass.fix()) % 360) / 45) * 45 % 360], seconds=1.2,
                     why=f"explore: leave the rock towards the road ({out} degrees)",
                     watch=Guard(stream, cal, out, None, hp0))  # fmt: skip
                time.sleep(0.4)
                full = stream.latest()
                if alarm := recovery_stop(hp0, health(full, cal)):
                    break
                if normal(full, ref) >= 0.55:
                    left = True
                    break
            if not left:
                recoveries.append(False)
                if alarm:
                    why_stop = alarm
                    break
                send("key", name="x", why="explore: let go (climbing?)")
                why_stop = "could not leave the rocks in three tries (or swimming, a menu, a fight)"
                break
            at = loc.locate(rg.look(cal.crop(full)))
            recoveries.append(at is not None)
            if at is None:
                why_stop = (
                    "lost after leaving the rocks: the place could not be found again"
                )
                break
            cov.walk(pos, at)
            pos = at
            visited.append(pos.copy())
            stuck[way] = stuck.get(way, 0) + 3
            walls.add(
                climbed_at, way
            )  # a rock is a wall: not this way from here again (2026-12-27: 11 climbs in one run)
            climbs_to_target += 1
            if (
                target is not None and climbs_to_target >= 2
            ):  # the way to this target is rock: give it up
                given_up, target, climbs_to_target = (
                    (given_up + [target])[-12:],
                    None,
                    0,
                )
            continue
    if "health went down" in why_stop or "health is low" in why_stop:
        hp = health(stream.latest(), cal)
        if hp is not None and hp < hp0 - 0.05:  # really hit: get away first, then end
            r = leave.on_map(sys.modules[__name__], rg, stream, cal, send, time.perf_counter, time.sleep, loc, cov, visited,
                             walls, compass, lambda f: normal(f, ref))  # fmt: skip
            with log.open("a") as f:
                f.write(json.dumps({"walked_away": r}) + "\n")
            why_stop += leave.told(r)
    stream.close(a.out / "recording", layout=cal.layout)
    save_map(mem, loc, visited, history, starts, walls)
    s = memory.summary(
        visited, cov, (time.perf_counter() - t_start) / 60, recoveries, ms
    )
    s["new_squares_this_run"] = len(cov.cells) - start_cells
    s["new_squares_per_minute"] = round(
        s["new_squares_this_run"] / max(s["minutes"], 1e-6), 1
    )
    print(json.dumps({"stopped": why_stop, "steps": len(visited) - 1, **s}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
