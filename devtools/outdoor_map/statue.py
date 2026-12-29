"""Jump to a Statue of the Seven through the big map: one checked way for all loops (night_loop, levelup_loop, way_eyes_pairs_loop).

Until 2026-12-28 every loop had its own copy. The copies left out everything right of x = 940, guessed the middle of the icon (14, 16)
instead of measuring it, noted a new area without looking whether she had arrived, and said "walking" without looking either.

    find(img, icon)                                  # what looks like a statue, and why a spot is not used
    jump(send, shot, icons, icon, areas, walking, sleep, safe)          # {"ok", "code", "why", "walking", ...}
    new_place([("a new waypoint", try_1), ...])      # one try after the other, stops as soon as she is not surely walking
    python statue.py --icon statue.png MAP.png ...   # offline: the spots on saved map pictures (no game, nothing pressed)

Spots right of x = 940 are only written down (``only_watched``) until a person has looked at them; ``wide=True`` uses them.
The map is never moved here. The names on the quiet list (genshin_finder/places.py) decide as before.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import teleport as tp  # noqa: E402

THR, SAME_ICON = 0.8, 12.0
OLD_EDGE = 940  # what the loops used before; the panel opens there only after the click
TRIES = 4
CHANGED = 12.0  # mean change of the panel's part of the picture after the click: a panel has opened
SAME_VIEW = 0.9  # the small map before and after looks the same: she is where she was

# why a jump did not happen; the loops and the reports use these words
CODES = ("ok", "icons_missing", "map_not_open", "no_statue_seen", "only_unreviewed", "no_other_place", "helper_refused", "no_panel",
         "place_not_quiet", "map_closed", "not_taken", "no_walking_screen", "same_place")  # fmt: skip


def find(img, icon, thr: float = THR, wide: bool = False) -> list:
    """Everything on the open map that looks like a statue, best first: {"x", "y" (the icon's middle, 1280-wide picture), "score", "use",
    "why_not"}. One statue gives one spot."""
    if icon is None or img is None:
        return []
    im = tp.small(img)
    h, w = icon.shape[:2]
    if im.shape[0] < h or im.shape[1] < w:
        return []
    r = cv2.matchTemplate(im, icon, cv2.TM_CCOEFF_NORMED)
    r[~np.isfinite(r)] = 0  # a flat picture has no answer
    out = []
    ys, xs = np.where(r > thr)
    for k in np.argsort(-r[ys, xs], kind="stable"):
        x, y = float(xs[k] + w / 2), float(ys[k] + h / 2)
        if any(math.hypot(x - s["x"], y - s["y"]) <= SAME_ICON for s in out):
            continue
        why = ""
        if not tp.on_map(x, y):
            why = "at_the_edge"  # the game's own buttons are there
        elif x >= OLD_EDGE and not wide:
            why = "only_watched"
        out.append({"x": x, "y": y, "score": round(float(r[ys[k], xs[k]]), 3), "use": not why, "why_not": why})  # fmt: skip
    return out


def _off(s) -> tuple:
    return s["x"] - tp.PLAYER[0], s["y"] - tp.PLAYER[1]


def order(spots, areas, far: bool = False) -> list:
    """The spots to try. For healing the nearest first. ``far``: a new place, so the furthest first, and none that is where she is now or
    beside a place that is used up."""
    use = [s for s in spots if s["use"]]
    if not far:
        return sorted(use, key=lambda s: math.hypot(*_off(s)))[:TRIES]
    used = [p for p, n in zip(areas.places[1:], areas.numbers[1:]) if n in areas.done or n == areas.area]  # fmt: skip

    def fresh(s):
        land = np.add(areas.world, _off(s))
        return math.hypot(*_off(s)) >= tp.NEAR and not any(math.hypot(*(land - p)) < tp.NEAR for p in used)  # fmt: skip

    return sorted(filter(fresh, use), key=lambda s: -math.hypot(*_off(s)))[:TRIES]


def _changed(before, after) -> float:
    a, b = tp.small(before)[:, 840:], tp.small(after)[:, 840:]
    return float(cv2.absdiff(a, b).mean())


def same_view(before, after) -> bool:
    """Two small-map crops show the same ground. The middle (she, her view cone) is left out."""
    if before is None or after is None or before.shape != after.shape:
        return False
    a, b = (cv2.cvtColor(v, cv2.COLOR_BGR2GRAY).astype(np.float32) if v.ndim == 3 else v.astype(np.float32) for v in (before, after))  # fmt: skip
    h, w = a.shape
    yy, xx = np.mgrid[:h, :w]
    ring = np.hypot(xx - w / 2, yy - h / 2) > 0.2 * min(h, w)
    a, b = a[ring], b[ring]
    if min(a.std(), b.std()) < 3:
        return False  # nothing to compare
    return float(np.corrcoef(a, b)[0, 1]) >= SAME_VIEW


def jump(send, shot, icons, icon, areas, walking, sleep, safe, far=False, wide=False, view=None, keep=None, wait_s=60.0) -> dict:  # fmt: skip
    """Open the map, look at up to four statues, jump to the first whose panel names a quiet place, and wait until she surely stands there.

    ``walking(img)``: the normal walking screen. ``safe(img)``: the open panel names a quiet place (True only). ``far``: a new place.
    ``view(img)``: the small map, to notice a jump that led nowhere. ``keep(img, x, y, code)``: gets the picture of every refused panel.
    The area memory changes only after an arrival that was seen twice. ``walking`` False in the answer: the run must end."""
    tried: list = []
    spots: list = []

    def answer(code, why, walks, **more):
        watched = [[round(s["x"]), round(s["y"]), s["score"]] for s in spots if s["why_not"] == "only_watched"]  # fmt: skip
        return {"ok": code == "ok", "code": code, "why": why, "walking": bool(walks), "statues": len(spots), "only_watched": watched, "tried": tried, **more}  # fmt: skip

    def back(code, why):
        r = tp.leave(why, send, shot, icons, walking, sleep)
        return answer(code, why, r["walking"])

    if icon is None or any(icons.get(n) is None for n in ("map_close",)):
        return answer("icons_missing", "the map icons are missing", walking(shot()))
    before = view(shot()) if view else None
    if not send("drive", keys=[], seconds=0.1).get("ok"):
        return answer("helper_refused", "the helper refused to stand still", walking(shot()))  # fmt: skip
    if not send("key", name="m", why="statue: open the map").get("ok"):
        return back("helper_refused", "the helper refused to open the map")
    sleep(2.5)
    img = shot()
    if not tp.map_open(img, icons):
        return back("map_not_open", "the map did not open")
    areas.align(tp.find_waypoints(img, icons))  # she has walked since the last jump
    spots = find(img, icon, wide=wide)
    todo = order(spots, areas, far)
    if not spots:
        return back("no_statue_seen", "no Statue of the Seven on this part of the map")
    if not todo:
        if any(s["use"] for s in spots):
            return back("no_other_place", "every statue on this part of the map is here or in a used-up place")  # fmt: skip
        return back("only_unreviewed", f"{len(spots)} statues seen, all at the edge or right of {OLD_EDGE} (not reviewed yet)")  # fmt: skip
    code = why = ""
    for s in todo:
        x, y = s["x"], s["y"]
        r = send("click", x=x, y=y - 2, image_width=1280, why="statue: look at a Statue of the Seven")  # fmt: skip
        sleep(1.6)
        if not r.get("ok"):
            return back("helper_refused", "the helper refused the click")
        panel = shot()
        # names on the map itself can be read as well, so first: has a panel opened at all?
        opened = tp.panel_open(panel, icons) or not tp.map_open(panel, icons) or _changed(img, panel) >= CHANGED  # fmt: skip
        good = opened and safe(panel) is True
        code = "ok" if good else "place_not_quiet" if opened else "no_panel"
        tried.append([round(x), round(y), s["score"], code])
        if good:
            break
        why = "the panel names no quiet place" if opened else "the click opened no panel"  # fmt: skip
        if keep:
            keep(panel, round(x), round(y), code)
        if not opened:
            continue
        if not send("key", name="escape", why="statue: not this one, close its panel").get("ok"):  # fmt: skip
            return back("helper_refused", "the helper refused to close the panel")
        sleep(1.2)
        img = shot()
        if not tp.map_open(img, icons):
            return back("map_closed", f"{why}, and the map closed")
    if code != "ok":
        return back(code, f"{why} ({len(tried)} looked at)")
    if not send("key", name="f", why="statue: jump to the Statue of the Seven (quiet place)").get("ok"):  # fmt: skip
        return back("helper_refused", "the helper refused to press Teleport")
    land = [float(v) for v in np.add(areas.world, _off(s))]
    sleep(5.0)
    t, still, there = 0.0, 0, 0
    while t < wait_s:
        seen = shot()
        # a statue's panel has another title than a waypoint's, so it is known by its picture
        the_panel = tp.panel_open(seen, icons) or _changed(panel, seen) < CHANGED / 2
        on_the_map = the_panel or tp.map_open(seen, icons)
        there = there + 1 if not on_the_map and walking(seen) else 0
        if there >= 2:  # twice in a row: a half-loaded picture is no arrival
            if view and same_view(before, view(seen)):
                return answer("ok" if not far else "same_place", "she stands where she was before", True, moved=False)  # fmt: skip
            areas.moved(land)
            return answer("ok", "arrived, seen twice", True, moved=True, pin=[round(x), round(y)], area=areas.area)  # fmt: skip
        still = still + 1 if on_the_map else 0
        if still >= tp.STILL:
            if the_panel and not send("key", name="escape", why="statue: not taken, close the panel").get("ok"):  # fmt: skip
                return answer("not_taken", "Teleport was pressed, but the panel stayed open; the helper refused to close it", False)  # fmt: skip
            sleep(2.0)  # the Escape may have closed both: then the map is only fading
            return back("not_taken", "Teleport was pressed, but the map stayed open")
        sleep(1.0)
        t += 1.0
    return answer("no_walking_screen", "the walking screen did not come back after the jump, nothing was pressed", False)  # fmt: skip


def hud_now(Hud, before, base=None):
    """The skill corner as it was at the start of the loop and as it is right now, before the map opens: whatever she looks like now is what
    "back again" looks like (another character in front, health that cannot be read)."""
    corner = None if before is None else Hud.corner(before)
    if corner is None or corner.std() < 5:
        return base
    hud = Hud(corner)
    if base is not None:
        hud.refs = [corner, *base.refs]
    return hud


def walking_screen(icons, hud, health):
    """``walking(img)`` for the loops: the skill corner looks like walking or her health can be read, and the map is not open. The corner alone
    is not enough: it looks different for each character in front."""

    def walking(img) -> bool:
        if img is None or tp.map_open(img, icons) or tp.panel_open(img, icons):
            return False
        return (hud is not None and hud.score(img) >= 0.55) or health(img) is not None

    return walking


def new_place(tries) -> dict:
    """``tries``: (name, function) pairs, each function gives {"ok", "why", "walking"}. The first that worked; if none did, ok is False and
    ``why`` lists every reason: the loop stops then instead of hunting on in an empty place. Stops at once when she is not surely walking."""
    said, last = [], {}
    for name, f in tries:
        last = f() or {}
        ok, walks = last.get("ok") is True, last.get("walking") is True
        said.append(f"{name}: {last.get('why', 'no answer')}")
        if not walks:
            return {"ok": False, "walking": False, "why": "; ".join(said), "by": name}
        if ok:
            return {**last, "ok": True, "walking": True, "why": last.get("why", ""), "by": name}  # fmt: skip
    return {"ok": False, "walking": last.get("walking") is True, "why": "; ".join(said), "by": None}  # fmt: skip


def main(argv=None) -> int:
    import argparse
    import json

    p = argparse.ArgumentParser(description="The statues on saved map pictures: no game, nothing pressed, nothing written.")  # fmt: skip
    p.add_argument("pictures", nargs="+")
    p.add_argument("--icon", required=True)
    a = p.parse_args(argv)
    icon, bad = cv2.imread(a.icon), 0
    if icon is None:
        p.error("the icon cannot be read")
    for name in a.pictures:
        img = cv2.imread(name)
        bad += img is None
        spots = find(img, icon)
        old = [s for s in spots if s["x"] < OLD_EDGE]
        print(json.dumps({"picture": Path(name).name, "read": img is not None, "statues": len(spots), "left_of_940": len(old), "spots": spots}))  # fmt: skip
    return int(bool(bad))


if __name__ == "__main__":
    raise SystemExit(main())
