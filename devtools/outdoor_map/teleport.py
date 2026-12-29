"""Teleport to a waypoint in a new area through the game's big map (Genshin Impact, keyboard layout, 1280-wide pictures).

Used by the walking explorer when it is boxed in and walking cannot get out (2026-12-27: a narrow beach between a lake and
a cliff, 0.5 new squares a minute). Every step is checked on the picture before the next one: the map must be open, the
clicked pin must open a "Teleport Waypoint" panel, and the walking screen must come back after the jump. Any failed check
closes the map with Escape and gives up. Only waypoints the player has unlocked (blue diamond) are used; nothing is bought.

The icons are cut from the owner's own game pictures and stay on this PC (``.dev-data/game_sessions/map_icons``):
``waypoint.png`` (an unlocked pin), ``teleport_header.png`` (the panel's title), ``map_close.png`` (the map's close button).

Areas: a teleport starts a new area with its own exploration memory (``area.json`` next to the memory files): the map of
one area does not join the next. ``world`` is a rough position in big-map pixels (the sum of the jumps), to pick a waypoint
far from the places already explored.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import cv2
import numpy as np

PLAYER = (640.0, 360.0)  # the map opens centred on the character
NEAR, FAR = (
    80.0,
    620.0,
)  # big-map pixels (1280 wide) from the character: not the same place, still on screen
SCREEN = (1280, 720)
TRIES = 3  # waypoints looked at before giving up
ICONS = ("waypoint", "teleport_header", "map_close")


def load_icons(folder) -> dict:
    folder = Path(folder)
    out = {}
    for name in ICONS:
        im = cv2.imread(str(folder / f"{name}.png"))
        if im is not None:
            out[name] = im
    return out


def small(img):
    return img if img.shape[1] == SCREEN[0] else cv2.resize(img, SCREEN)


def map_open(img, icons, thr=0.8) -> bool:
    """The big map is on screen: its close button in the top right corner."""
    t = icons.get("map_close")
    if t is None:
        return False
    return (
        float(
            cv2.matchTemplate(
                small(img)[0:70, 1150:1280], t, cv2.TM_CCOEFF_NORMED
            ).max()
        )
        >= thr
    )


def panel_open(img, icons, thr=0.8) -> bool:
    """A "Teleport Waypoint" panel is open on the right (and not another kind of panel)."""
    t = icons.get("teleport_header")
    if t is None:
        return False
    return (
        float(
            cv2.matchTemplate(small(img)[0:60, 900:1280], t, cv2.TM_CCOEFF_NORMED).max()
        )
        >= thr
    )


def unlocked(pin) -> bool:
    """An unlocked waypoint has a blue diamond in its pin; a locked one is grey."""
    hsv = cv2.cvtColor(pin, cv2.COLOR_BGR2HSV)
    blue = (
        (hsv[..., 0] > 88)
        & (hsv[..., 0] < 110)
        & (hsv[..., 1] > 120)
        & (hsv[..., 2] > 120)
    )
    return blue.mean() > 0.03


def find_waypoints(img, icons, thr=0.7) -> list:
    """Unlocked waypoint pins on the big map: (x, y) of the pin's middle, 1280-wide picture."""
    t = icons.get("waypoint")
    if t is None:
        return []
    im = small(img)
    r = cv2.matchTemplate(im, t, cv2.TM_CCOEFF_NORMED)
    h, w = t.shape[:2]
    ys, xs = np.where(r >= thr)
    found = []
    for x, y in sorted(zip(xs, ys), key=lambda q: -r[q[1], q[0]]):
        if any(abs(x - a) <= 10 and abs(y - b) <= 10 for a, b in found):
            continue
        found.append((int(x), int(y)))
    return [
        (x + w / 2, y + h / 2)
        for x, y in found
        if x > 60 and unlocked(im[y : y + h, x : x + w])
    ]


SAME_PX = 12.0  # two pins closer than this are the same one: the map opens centred on her, and she has walked since


def on_map(x, y, spare: float = 0.0) -> bool:
    """A place on the open map where a click meets a pin and none of the buttons at the edges. The panel on the right opens only after
    the click, so pins there can be clicked too (the PC did it by hand on 2026-12-28; until then everything right of 940 was left out)."""
    return 60 + spare < x <= 1200 - spare and 60 + spare <= y <= 660 - spare


def pick(points, world, places, near=NEAR, far=FAR, refused=(), known=False):
    """The waypoint that lands furthest from every place explored (``places``, big-map pixels in the world frame), not too
    close to the character and still well on screen. ``refused``: pins looked at before that were no quiet place. ``known``: fleeing, so the other
    way round: the one closest to a place she has been to before, new ground does not matter. None when no waypoint qualifies."""
    best = None
    for x, y in points:
        off = np.array([x - PLAYER[0], y - PLAYER[1]])
        d = float(np.hypot(*off))
        if not near <= d <= far or not on_map(x, y):
            continue
        land = np.asarray(world, float) + off
        if any(np.hypot(*(land - np.asarray(q, float))) < SAME_PX for q in refused):
            continue
        gap = min(
            (float(np.hypot(*(land - np.asarray(p, float)))) for p in places),
            default=math.inf,
        )
        gap = -gap if known else gap
        if best is None or gap > best[0]:
            best = (gap, (x, y), land)
    if best is None or (best[0] < near and not known):
        return None
    return best[1], best[2]


def _near(q, places, within) -> bool:
    return any(np.hypot(*np.subtract(q, p)) < within for p in places)


BESIDE_PX = 150.0  # so close to a place whose own name was quiet, a panel that names only the region will do
GOOD_GROUND = 5.0  # new squares a minute: so much in a run, and a rocky area is no longer avoided
AGAIN = 3  # so often a waypoint may be the goal of a way in vain (not found on the picture, not where it was thought)


def clickable(frm, to, spare: float = 0.0) -> bool:
    """Can ``to`` be clicked on the map that opens at ``frm``? ``spare``: she walks a little before the next jump."""
    x, y = np.subtract(to, frm) + PLAYER
    d = float(np.hypot(*np.subtract(to, frm)))
    return on_map(x, y, spare) and NEAR + spare <= d <= FAR - spare  # fmt: skip


RULE = 3  # of the check that refuses a waypoint


class Areas:
    """Which area the explorer is in, and where earlier areas were (big-map pixels)."""

    def __init__(self, path):
        self.path = Path(path)
        d = json.loads(self.path.read_text()) if self.path.exists() else {}
        self.area = int(d.get("area", 0))
        self.world = d.get("world", [0.0, 0.0])
        self.her = None  # where she is, while the open map is moved and ``world`` is the middle of the screen
        self.places = d.get("places", [[0.0, 0.0]])
        # which area each place belongs to; unknown for old files that do not fit
        old = list(range(len(self.places))) if len(self.places) == self.area + 1 else [None] * (len(self.places) - 1) + [self.area]  # fmt: skip
        self.numbers = d.get("numbers", old)
        self.pins = d.get("pins", [])  # every waypoint seen so far
        self.hopped = d.get("stepped", [])  # far waypoints she has gone towards once
        # new squares a minute of the last run in each area
        self.yields = {int(k): v for k, v in d.get("yields", {}).items()}
        self.missed = dict(
            d.get("missed", {})
        )  # remembered pin -> looks in a row without it
        # landed there, and its own name was on the quiet list; older files: every waypoint she was allowed to use
        self.quiet = d.get("quiet", [list(p) for p in self.places[1:]])
        self.later = d.get(
            "later", []
        )  # only the region was named and no quiet place is near yet
        self.on_the_way = d.get(
            "on_the_way", False
        )  # landed only to jump on from there
        self.done = d.get("done", [])  # areas that are used up
        # areas she could only leave by a jump out of the rocks (PC, 2026-12-29: 48, 49, 48, 49, one new square in 5 minutes)
        self.rough = d.get("rough", [])
        self.top = max([self.area] + [n for n in self.numbers if n is not None])
        # refused before the name check could tell the panel from the map behind it (2026-12-28): asked again
        self.refused = d.get("refused", []) if d.get("rule") == RULE else []

    def memory(self, base) -> str:
        """The memory path of the current area: the first area keeps the old name."""
        return str(base) if self.area == 0 else f"{base}-area{self.area}"

    def moved(self, land, on_the_way=False) -> None:
        """Landed there. Back at a known waypoint its old memory is used again, so old ground is not counted as new."""
        self.on_the_way = on_the_way
        self.her = None
        self.world = [float(land[0]), float(land[1])]
        gaps = [(float(np.hypot(*np.subtract(p, self.world))), n) for p, n in zip(self.places[1:], self.numbers[1:]) if n]  # fmt: skip
        if gaps and min(gaps)[0] < SAME_PX:
            self.area = min(gaps)[1]
        else:
            self.top += 1
            self.area = self.top
            self.places.append(self.world)
            self.numbers.append(self.area)
        self._keep()

    def align(self, points, reach=150.0, near=5.0) -> int:
        """Where she is now, from the waypoints on the map: they stand still, she has walked since the last teleport. Moves
        ``world`` by the shift that fits most waypoints seen before (three at least). Returns how many fitted."""
        now = np.asarray(points, float).reshape(-1, 2) - PLAYER + self.world
        seen, best, shift = np.asarray(self.pins, float).reshape(-1, 2), 0, np.zeros(2)
        if len(now) and len(seen):
            all_ = (seen[None] - now[:, None]).reshape(-1, 2)
            for d in all_[np.argsort(np.hypot(*all_.T))]:
                if np.hypot(*d) > reach:
                    break
                gap = np.hypot(*np.moveaxis(seen[None] - (now + d)[:, None], 2, 0))
                fits = int((gap.min(1) < near).sum())
                if fits > best:
                    ok = gap.min(1) < near
                    best, shift = fits, (seen[gap.argmin(1)][ok] - now[ok]).mean(0)
        if best < 3:
            best, shift = 0, np.zeros(2)
        self.world = [float(v) for v in np.asarray(self.world, float) + shift]
        for q in now + shift:
            if not len(seen) or np.hypot(*(seen - q).T).min() >= near:
                self.pins.append([round(float(v), 1) for v in q])
        if best:
            self.forget(now + shift)
            self.settle()
        self._keep()
        return best

    def look_from(self, dx, dy, points) -> bool:
        """The open map was moved by about (dx, dy): find out how far really, from the waypoints that were on it before too. False, and
        nothing is noted, when fewer than three are recognised."""
        before, pins, missed = list(self.world), list(self.pins), dict(self.missed)
        self.her = self.her or before
        self.world = [before[0] + dx, before[1] + dy]
        if self.align(points) >= 3:
            return True
        self.world, self.pins, self.missed = before, pins, missed
        return False

    def back_to_her(self) -> None:
        """The map was closed: it opens in the middle again."""
        if self.her is not None:
            self.world, self.her = self.her, None
            self._keep()

    def forget(self, seen) -> None:
        """Pins that should be on this map but were not found three looks in a row are no pins: noted when ``world`` was off (her real
        map on 2026-12-28: 7 of the 15 around Springvale). The route planning would aim at them."""
        seen = np.asarray(seen, float).reshape(-1, 2)
        keep = []
        for q in self.pins:
            key, off = f"{q[0]},{q[1]}", np.subtract(q, self.world)
            if np.hypot(*(seen - q).T).min() < SAME_PX:
                self.missed.pop(key, None)
            elif on_map(*(off + PLAYER), 25.0) and np.hypot(*off) > NEAR:
                self.missed[key] = self.missed.get(key, 0) + 1
                if self.missed[key] >= 3:
                    del self.missed[key]
                    continue
            keep.append(q)
        self.pins = keep

    def settle(self, reach=60.0) -> None:
        """Places noted beside their waypoint go onto it. A jump by hand is noted without looking at the map first, so it is off by
        as much as she had walked (night of 2026-12-28: known waypoints were not recognised, and there was no way out)."""
        pins = np.asarray(self.pins, float).reshape(-1, 2)
        for name in ("places", "quiet"):
            for i, p in enumerate(getattr(self, name)):
                if name == "places" and i == 0:
                    continue  # where she stood at the very start, no waypoint
                gap = np.hypot(*(pins - np.asarray(p, float)).T)
                # only when there is no doubt which one it was
                if SAME_PX <= gap.min() < reach and (gap < 1.5 * reach).sum() == 1:
                    getattr(self, name)[i] = [float(v) for v in pins[gap.argmin()]]

    def used_up(self) -> None:
        self.done = sorted({*self.done, self.area})
        self._keep()

    def open_places(self) -> list:
        """Waypoints she knows in areas that are not used up and where she did not get stuck in rocks."""
        return [p for p, n in zip(self.places[1:], self.numbers[1:]) if n and n not in self.done and n not in self.rough and n != self.area]  # fmt: skip

    def among_rocks(self, but=0) -> list:
        """Waypoints in rocky areas, this one too: only when there is nothing else. ``but``: without those left longest ago."""
        return [p for p, n in zip(self.places[1:], self.numbers[1:]) if n and n in self.rough[but:]]  # fmt: skip

    def got_stuck(self) -> None:
        self.rough = [n for n in self.rough if n != self.area] + [self.area]  # the last one at the end
        self._keep()

    def once_more(self, points):
        """Nothing new and no way to anything new: the known place on this map whose last run still brought most, to look there once more
        (night of 2026-12-28: five runs of 5 minutes with 0 or 1 new squares, because staying was all that was left)."""
        # only where the last run brought more than the one here
        best = (self.yields.get(self.area, 5.0), None)
        for p in points:
            land = np.subtract(p, PLAYER) + self.world
            if not clickable(self.world, land) or _near(land, self.no(), SAME_PX):
                continue
            here = [n for q, n in zip(self.places[1:], self.numbers[1:]) if n and n != self.area and n not in self.rough and np.hypot(*(land - q)) < SAME_PX]  # fmt: skip
            if here:
                y = self.yields.get(here[0], 5.0)
                if y > best[0]:
                    best = (y, (p, land))
        return best[1]

    def brought(self, per_minute) -> None:
        self.yields[self.area] = round(float(per_minute), 1)
        if per_minute >= GOOD_GROUND:  # she did find a way there
            self.rough = [n for n in self.rough if n != self.area]
        self._keep()

    def look_again(self) -> None:
        self.done = [n for n in self.done if n != self.area]
        self._keep()

    def step_towards_new(self, points):
        """The first jump of the shortest way to a waypoint nobody has looked at yet. None when there is no way."""
        new = [q for q in self.pins if not _near(q, self.places, NEAR) and not _near(q, self.no(), SAME_PX)]  # fmt: skip

        def tried(q) -> int:
            return sum(np.hypot(*np.subtract(q, h)) < SAME_PX for h in self.hopped)

        new = [q for q in new if tried(q) < AGAIN]
        # stepping stones: the waypoints she has been to, and those beside a place she knows (the first place of all is
        # where she stood at the start, no waypoint; the one beside it is often the only way back to the middle)
        beside = [q for q in self.pins if _near(q, self.places, NEAR) and not _near(q, self.places[1:], SAME_PX)]  # fmt: skip
        known = [p for p in self.places[1:] + beside if not _near(p, self.no(), SAME_PX)]  # fmt: skip
        here = {}  # known places on this map -> their pin
        for p in points:
            land = np.subtract(p, PLAYER) + self.world
            for i, k in enumerate(known):
                if np.hypot(*(land - k)) < SAME_PX and clickable(self.world, land):
                    here[i] = (p, land)
        first, todo = {i: i for i in here}, list(here)
        while todo and new:
            i = todo.pop(0)
            goals = [q for q in new if clickable(known[i], q)]
            if goals:
                # the one that stays clickable after a little walking, tried least
                goal = min(goals, key=lambda q: (tried(q), not clickable(known[i], q, 25.0)))  # fmt: skip
                self.hopped.append(goal)
                self._keep()
                return here[first[i]]
            for j, k in enumerate(known):
                if j not in first and clickable(known[i], k):
                    first[j] = first[i]
                    todo.append(j)
        return None

    def near_quiet(self, land) -> bool:
        return _near(land, self.quiet, BESIDE_PX)

    def no(self) -> list:
        """Waypoints not to be clicked: refused by name, and those that only become possible with a quiet place beside them."""
        return self.refused + [q for q in self.later if not self.near_quiet(q)]

    def wait_for(self, land) -> None:
        self.later = (self.later + [[float(land[0]), float(land[1])]])[-200:]
        self._keep()

    def refuse(self, land) -> None:
        self.refused = (self.refused + [[float(land[0]), float(land[1])]])[-200:]
        self._keep()

    def _keep(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps({"area": self.area, "world": self.her or self.world, "places": self.places, "refused": self.refused, "numbers": self.numbers, "rule": RULE, "pins": self.pins, "done": self.done, "rough": self.rough, "stepped": self.hopped, "on_the_way": self.on_the_way, "quiet": self.quiet, "yields": self.yields, "later": self.later, "missed": self.missed}))  # fmt: skip


# How the open map is moved, one step after the other: once around her, then further out to both sides
MOVES = ((400, 0), (0, -280), (-400, 0), (-400, 0), (0, 280), (0, 280), (400, 0), (400, 0), (400, 0), (0, -280))  # fmt: skip
MOST_PANELS = 8  # panels read in one go while the map is moved


def further(send, shot, icons, areas, sleep, moves):
    """Move the open map until a waypoint nobody has looked at is on it. The waypoints on the screen then, or None."""
    for dx, dy in moves:
        r = send("drag", x1=640 + dx / 2, y1=360 + dy / 2, x2=640 - dx / 2, y2=360 - dy / 2, image_width=1280, seconds=0.8, why="teleport: move the map")  # fmt: skip
        if not r.get("ok"):  # an older helper cannot do it
            return None
        sleep(1.0)
        img = shot()
        if not map_open(img, icons):
            return None
        pts = find_waypoints(img, icons)
        if not areas.look_from(dx, dy, pts):
            return None  # not sure where this is
        if pick(pts, areas.world, areas.places, refused=areas.no()) is not None:
            return pts
    return None


def go(*args, move_map=False, **kw) -> dict:
    """``_go``, see there. ``move_map``: when nothing new is on the map as it opens, it is moved to look further away (needs helper
    version 5); found nothing there either: once more without."""
    areas = args[3] if len(args) > 3 else kw["areas"]
    try:
        r = _go(*args, moves=MOVES if move_map else (), **kw)
    finally:
        areas.back_to_her()
    if move_map and not r["ok"] and r["walking"] and r["why"].startswith(NO_WAY):
        return _go(*args, **kw)
    return r


def leave(why, send, shot, icons, walking, sleep, stuck=False) -> dict:
    """Close the map after a failed try, and say whether the walking screen is really back."""
    # look first, then press: Escape only while the map is seen, at most three times, and 4 s for the map to close. On a map that
    # is closing already it would open the game's menu (2026-12-28: a run ended "the walking screen is not back" though she
    # stood there unhurt). Neither map nor walking for 8 s: something else is open, one Escape.
    pressed, waited, blind = 0, 9.9, 0.0
    while True:
        seen = shot()
        if walking(seen):
            return {"ok": False, "why": why, "walking": True}
        if map_open(seen, icons):
            blind = 0.0
            press = waited >= 4.0
            if press and pressed >= 3:
                break
        elif stuck:  # among rocks there is no walking screen to wait for
            break
        else:
            blind += 0.4
            press = blind >= 8.0 and not pressed
            if blind >= 8.0 and not press:
                break
        if press:
            if not send("key", name="escape", why="teleport: close the map").get("ok"):  # fmt: skip
                break
            pressed, waited, blind = pressed + 1, 0.0, 0.0
        sleep(0.4)
        waited += 0.4
    return {"ok": False, "why": why, "walking": bool(walking(shot()))}


def _go(
    send,
    shot,
    icons,
    areas: Areas,
    walking,
    sleep,
    wait_s=30.0,
    stuck=False,
    safe=None,
    known=False,
    moves=(),
) -> dict:
    """Open the map, pick a waypoint, teleport, wait for the walking screen. ``shot()`` returns a fresh game picture,
    ``walking(img)`` says whether the normal walking screen is back. Returns {"ok": bool, "why": str, "walking": bool, ...};
    without ``walking`` the run must end: no walking key may go into a map, a menu or a loading screen. ``stuck``: she hangs
    on a rock, so there is no walking screen to come back to: Escape is pressed only while the map itself is seen.
    ``known``: fleeing, a place she has been to is best (night of 2026-12-28: no new quiet one was found, and she stayed with the enemy).
    ``safe(img)``: asked while a waypoint's panel is open (it names the place); False: another waypoint, at most TRIES. First night,
    2026-12-28: a jump into Stormterror's Lair cost three characters."""

    def back(why):
        return leave(why, send, shot, icons, walking, sleep, stuck)

    if any(name not in icons for name in ICONS):
        return {"ok": False, "why": "the map icons are missing", "walking": True}
    if not send("key", name="m", why="teleport: open the map").get("ok"):
        return back("the helper refused to open the map")
    sleep(2.5)
    img = shot()
    if not map_open(img, icons):
        return back("the map did not open")
    pts = find_waypoints(img, icons)
    areas.align(pts)
    if stuck and not known:
        areas.got_stuck()
    why = ""
    moves, moved = iter(() if known or stuck else moves), False
    for n in range(
        MOST_PANELS if areas is not None and not (known or stuck) else TRIES
    ):
        if n >= TRIES and not moved:
            return back(why)
        step = again = False
        to_known = known or (stuck and n == TRIES - 1)
        left = [q for q in pts if any(np.hypot(*(np.subtract(q, PLAYER) + areas.world - np.asarray(p))) < SAME_PX for p in areas.open_places())]  # fmt: skip
        # fleeing or out of rocks: a known place that is not used up first (05:09 and 05:13 the same night: the closest one was)
        choice = pick(left, areas.world, areas.places, refused=areas.no(), known=True) if to_known else None  # fmt: skip
        if choice is None:
            bad = [] if known else areas.among_rocks()  # from an enemy any place will do
            choice = pick(pts, areas.world, areas.places, refused=areas.no() + bad, known=to_known)  # fmt: skip
        if choice is None and not known and not stuck:
            seen = further(send, shot, icons, areas, sleep, moves)
            if seen is not None:
                pts, moved = seen, True
                choice = pick(pts, areas.world, areas.places, refused=areas.no())
            elif areas.her is not None:  # the map stands elsewhere now
                return back(NO_WAY)
        if choice is None and not known:
            # nothing new and quiet in reach: back to a known area that still has new ground, or on towards a waypoint further away
            choice = pick(left, areas.world, areas.places, refused=areas.no(), known=True)  # fmt: skip
            if choice is None:
                choice = areas.step_towards_new(pts)
                step = choice is not None
            if choice is None:
                choice = areas.once_more(pts)
                again = choice is not None
            if choice is None and stuck:
                # among rocks a used-up place is still better than staying here (04:00 the same night: it came first, and
                # the next run walked 5 minutes in old ground)
                # and among rocky ones the one left longest ago, never to and fro between two
                for but in range(len(areas.rough) + 1):
                    choice = choice or pick(pts, areas.world, areas.places, refused=areas.no() + areas.among_rocks(but), known=True)  # fmt: skip
        if choice is None:
            return back(f"{NO_WAY} ({len(pts)} on screen)" if not n else why)
        (x, y), land = choice
        r = send("click", x=float(x), y=float(y) - 2, image_width=1280, why="teleport: choose a waypoint in a new area")  # fmt: skip
        sleep(1.5)
        if not r.get("ok"):
            return back("the helper refused the click")
        panel = shot()
        opened = panel_open(panel, icons)
        said = safe is None or (safe(panel) if opened else False)
        if opened and (said is True or (said == "near" and areas.near_quiet(land))):
            break
        # another kind of pin, or a list of pins that lie close together (night run, 2026-12-28): the next one
        why = "no waypoint in a place known to be quiet" if opened else "the clicked pin did not open a Teleport Waypoint panel"  # fmt: skip
        if opened and said == "near":
            areas.wait_for(land)
        else:
            areas.refuse(land)
        pts = [q for q in pts if q != (x, y)]
        if not send("key", name="escape", why="teleport: not this pin, close the panel").get("ok"):  # fmt: skip
            return back("the helper refused to close the panel")
        sleep(1.2)
        if not map_open(shot(), icons):  # Escape closed the map too
            return back(f"{why}, and the map closed")
    else:
        return back(why)
    if not send("key", name="f", why="teleport: press Teleport").get("ok"):
        return back("the helper refused to press Teleport")
    t, still = 0.0, 0
    sleep(5.0)
    # loading: nothing is pressed. After ``wait_s`` as long again (at least 30 s), it may only be slow
    while t < wait_s + max(30.0, wait_s):
        seen = shot()
        if walking(seen):
            if said is True and safe is not None:
                areas.quiet.append([float(land[0]), float(land[1])])
            areas.moved(land, on_the_way=step)
            if again:
                areas.look_again()
            return {
                "ok": True,
                "why": "teleported",
                "walking": True,
                "pin": [round(x), round(y)],
                "on_the_way": step,
                "area": areas.area,
            }
        # the panel or the map seen again and again: Teleport was not taken, so she is where she was
        still = still + 1 if panel_open(seen, icons) or map_open(seen, icons) else 0
        if still >= STILL:
            return _close(send, shot, icons, walking, sleep)
        sleep(1.0)
        t += 1.0
    why = "the walking screen did not come back after the jump: no map and no panel either, nothing was pressed"
    return {"ok": False, "why": why, "walking": False}


NO_WAY = "no unlocked waypoint far enough from the explored places"
STILL = 5  # looks in a row, a second apart, that show the map or its panel after Teleport was pressed


def _close(send, shot, icons, walking, sleep) -> dict:
    """Teleport was pressed, but the map or the panel stayed. Escape only while one of them is seen, once for each (panel, then
    map), and after each a look for 4 seconds: a second Escape on a map that is just closing would open the game's menu."""
    why = "Teleport was pressed, but the map stayed open"
    for name, there in (("panel", panel_open), ("map", map_open)):
        if not there(shot(), icons):
            continue
        if name == "panel":
            why = "Teleport was pressed, but the panel stayed open"
        if not send("key", name="escape", why=f"teleport: not taken, close the {name}").get("ok"):  # fmt: skip
            return {"ok": False, "why": f"{why}; the helper refused to close it", "walking": False}  # fmt: skip
        for _ in range(10):
            sleep(0.4)
            seen = shot()
            if walking(seen):
                return {"ok": False, "why": f"{why}; closed again", "walking": True}
            if name == "panel" and map_open(seen, icons) and not panel_open(seen, icons):  # fmt: skip
                sleep(
                    2.0
                )  # the Escape may have closed both: then the map is only fading
                break
    return {"ok": False, "why": f"{why}, and could not be closed", "walking": bool(walking(shot()))}  # fmt: skip
