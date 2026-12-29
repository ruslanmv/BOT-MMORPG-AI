"""Follow the game's chest marker while exploring (the owner's wish, 2026-12-28): a white chest in a grey diamond that floats in the
3D view over the chest, or sits at the edge of the screen while the chest is out of sight.

``find`` looks for it, ``Follow`` turns it into a compass way for a short time. It never sends anything: the explorer walks there with
all its own checks (water, rocks, walls, enemies, health), and F is pressed only by the explorer's panel step (``--chests``).

The icon is cut from the game and stays on that PC: .dev-data/game_sessions/map_icons/chest_marker.png (28x26 at 1280x720).
Measured there on 979 saved pictures: 69 with the marker in 18 meetings, 0.96-0.99; below 0.9 only icons of the party list.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import cv2
import numpy as np

SURE = 0.8  # live on the PC the marker scores 0.81-0.94 (2026-12-28): 0.9 lost it every other look; the HUD is masked
# parts of the 1280x720 screen without the marker: small map, party list, the texts and skills at the bottom (x0, y0, x1, y1)
HUD = ((0, 0, 250, 190), (1120, 0, 1280, 720), (0, 665, 1280, 720))
DEGREES_PER_PIXEL = 0.9 / 11.5  # 0.9 mouse counts a pixel, 11.5 counts a degree
LOW_EDGE = 620  # down here it means: behind her
SIDE_EDGES, ASIDE = (150, 1090), 80.0  # stopped at the side of the screen: further round than the picture shows
LOOKS = 2  # so many looks in a row before she turns off her way
FOR_S, GONE_S, REST_S = 40.0, 5.0, 20.0
AHEAD_PX = 30.0  # the target is put so far that way on the small map
DONE_PX = 40.0  # one chest: no second try this close to where the first one ended


def load(folder):
    im = cv2.imread(str(Path(folder) / "chest_marker.png"), cv2.IMREAD_GRAYSCALE)
    return im if im is not None and im.std() > 5 else None


def find(full, icon, sure: float = SURE):
    """(x, y, score) of the marker's middle on a 1280x720 screen, or None."""
    g = cv2.cvtColor(full, cv2.COLOR_BGR2GRAY)
    if g.shape != (720, 1280):
        g = cv2.resize(g, (1280, 720), interpolation=cv2.INTER_AREA)
    m = np.nan_to_num(cv2.matchTemplate(g, icon, cv2.TM_CCOEFF_NORMED), posinf=0, neginf=0)  # fmt: skip
    h, w = icon.shape
    for x0, y0, x1, y1 in HUD:
        m[max(0, y0 - h // 2) : max(0, y1 - h // 2), max(0, x0 - w // 2) : max(0, x1 - w // 2)] = 0  # fmt: skip
    _, score, _, (x, y) = cv2.minMaxLoc(m)
    return (x + w // 2, y + h // 2, round(float(score), 3)) if score >= sure else None


def bearing(x: float, y: float) -> float:
    """Degrees from the middle of the view, right is positive. At an edge the chest is out of sight: about there, look again after the turn."""
    side = (x - 640) * DEGREES_PER_PIXEL
    if y >= LOW_EDGE:
        return math.copysign(135.0, side or 1.0)
    return side if SIDE_EDGES[0] < x < SIDE_EDGES[1] else math.copysign(ASIDE, side)


class Follow:
    """When to go to the marker, which way, and when to leave it. Places on the small map, in its pixels."""

    def __init__(self, icon, file=None):
        self.icon, self.file = icon, Path(file) if file else None
        self.done = []
        if self.file and self.file.exists():
            rows = self.file.read_text(encoding="utf-8").splitlines()
            self.done = [json.loads(x) for x in rows if x.strip()]
        self.way = None  # compass degrees while she goes there
        self.began = self.seen_at = self.row = self.climbs = 0
        self.start = self.last = None
        self.rest_until = 0.0
        self.count = {"seen": 0, "followed": 0, "chest": 0, "given_up": 0, "lost_sight": 0, "broken_off": 0}  # fmt: skip

    @property
    def active(self) -> bool:
        return self.way is not None

    def look(self, now, full, pos, cam, may: bool, climbs: int = 0):
        """One look. ``may``: healthy, nobody near, the place is sure. Returns the way to go, or None."""
        if self.active and not may:
            return self._end(now, pos, "broken_off")  # not the chest's fault: it may be tried again
        at = find(full, self.icon) if may else None
        self.row = self.row + 1 if at else 0
        self.count["seen"] += bool(at)
        if self.active:
            if at:
                self.way, self.seen_at, self.last = (cam + bearing(*at[:2])) % 360, now, at  # fmt: skip
            if climbs - self.climbs >= 2 or now - self.began > FOR_S:
                return self._end(now, pos, "given_up")
            if now - self.seen_at > GONE_S:
                return self._end(now, pos, "lost_sight")
            return self.way
        if self.row < LOOKS or now < self.rest_until or self._known(pos):
            return None
        self.way, self.last = (cam + bearing(*at[:2])) % 360, at
        self.began = self.seen_at = now
        self.climbs, self.start = climbs, np.array(pos, float)
        self.count["followed"] += 1
        return self.way

    def arrived(self, now, pos) -> None:
        """The chest's panel is there."""
        if self.active:
            self._end(now, pos, "chest")

    def target(self, pos):
        a = math.radians(self.way)
        return np.asarray(pos, float) + AHEAD_PX * np.array([math.sin(a), -math.cos(a)])

    def _known(self, pos) -> bool:
        return any(math.dist(p, pos) < DONE_PX for d in self.done for p in d["at"])

    def _end(self, now, pos, how: str) -> None:
        self.count[how] += 1
        if how in ("chest", "given_up"):
            # after a chest only the place itself: another one may be close to where she started
            at = [pos] if how == "chest" else [self.start, pos]
            d = {"how": how, "at": [[round(float(v), 1) for v in p] for p in at]}
            self.done.append(d)
            if self.file:
                self.file.parent.mkdir(parents=True, exist_ok=True)
                with self.file.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(d) + "\n")
        self.way, self.row = None, 0
        self.rest_until = now + (3.0 if how == "chest" else REST_S)
