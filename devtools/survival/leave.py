"""Hit while fighting is off: walk away first, then end the run. Never attacks, never heals, never opens anything.

The owner asked for it on 2026-12-27: until then the run stopped and the character stood beside the enemy.
Which way: away from every enemy health bar in sight; with none in sight (it may be behind the camera) back along the own trail,
because that ground is known. Never towards water or a known wall. An enemy follows for a while, so it goes FAR_PX away, then
stands and watches; hit or followed again, it goes on. It ends after LONGEST_S at the latest, and at once when the health cannot be read, the character changed, or the walking screen is gone.
"""

from __future__ import annotations

import math

import numpy as np

LOOK_S, STUCK_S, QUIET_S, WATCH_S, ENOUGH_S, LONGEST_S = 0.1, 1.2, 3.0, 4.0, 20.0, 40.0
FAR_PX = 20.0  # about 10 seconds of running on the minimap
REACH_PX = 24.0  # so far it can have come since the last sure place
TRAIL_PX = 12.0  # how far back on the trail it looks for a direction
HIT = 0.025  # a smaller drop is only an unsteady reading
CHANGED = 0.2  # health jumps up by itself: another character came in, this one fainted


def trail_way(pos, visited) -> float | None:
    """The compass way back along the own trail, or None when it hardly walked yet."""
    for p in reversed(visited):
        d = np.asarray(p, float) - pos
        if np.hypot(*d) >= TRAIL_PX:
            return math.degrees(math.atan2(d[0], -d[1])) % 360
    return None


def apart(a, b) -> float:
    return abs((a - b + 180) % 360 - 180)


def choose(free, bars, back) -> int | None:
    """``free``, ``bars``, ``back``: compass ways. The free way with the most room to the bars; the trail decides between
    ways of nearly the same room. None: no free way."""

    def score(w):
        room = min((apart(w, b) for b in bars), default=180.0)
        return min(room, 135.0) - (0.3 * apart(w, back) if back is not None else 0.0)

    return max(free, key=score, default=None)


def leave(look, go, let_go, clock, sleep, pos, visited, free_ways) -> dict:
    """``look()`` -> dict(health, walking, bars, pos): one fresh picture; ``pos`` None when the place is unknown.
    ``go(way)`` -> dict(ok): keeps running a compass way for a moment, None stands still. ``let_go()`` drops from a rock.
    ``free_ways(blocked)`` -> compass ways without water or a known wall, for the last picture."""
    start = last_loss = clock()
    hit_at = pos = np.asarray(pos, float)
    before, watch, way, since = None, None, None, (start, pos)
    blocked, turns, dropped, unread = [], 0, False, 0

    def end(away, why):
        go(None)
        return {"away": away, "why": why, "turns": turns, "seconds": round(clock() - start, 1), "health": before}  # fmt: skip

    while True:
        s = look()
        now = clock()
        if s["health"] is None:
            unread += 1
            go(None)
            way = None
            if unread >= 3:
                return end(False, "health cannot be read")
            sleep(0.2)
            continue
        unread = 0
        if before is not None and s["health"] > before + CHANGED:
            return end(False, "another character came in: this one may have fainted")
        if before is not None and s["health"] < before - HIT:
            last_loss = now
        before = s["health"]
        if not s["walking"]:
            go(None)
            if dropped:
                return end(False, "the walking screen is gone")
            dropped = True  # it ran up a rock: let go once and take another way
            blocked, way = blocked + ([way] if way is not None else []), None
            let_go()
            continue
        dropped = False
        pos = np.asarray(s["pos"], float) if s["pos"] is not None else pos
        if now - start >= LONGEST_S:
            return end(False, "still in sight or still losing health")
        far = np.hypot(*(pos - hit_at)) >= FAR_PX or now - last_loss >= ENOUGH_S
        if far and not s["bars"] and now - last_loss >= QUIET_S:
            if watch is None:  # stand and look whether it comes after
                go(None)
                watch, way = now, None
            if now - watch >= WATCH_S:
                return end(True, "nobody near any more")
            sleep(LOOK_S)
            continue
        watch = None
        if way is not None and now - since[0] >= STUCK_S:
            if s["pos"] is not None and np.hypot(*(pos - since[1])) < 0.5:
                blocked, way = blocked + [way], None
            since = (now, pos)
        free = free_ways(blocked)
        # keep the way while it is good: every turn lets the enemy catch up
        if way not in free or any(apart(way, b) < 60 for b in s["bars"]):
            new = choose(free, s["bars"], trail_way(pos, visited))
            if new is None:
                return end(False, "no free way")
            if new != way:
                way, turns, since = new, turns + 1, (now, pos)
        r = go(way)
        if not r.get("ok"):
            return end(False, f"the helper refused: {r.get('error')}")
        sleep(LOOK_S)


def on_map(ex, rg, stream, cal, send, clock, sleep, loc, cov, visited, walls, compass, walking) -> dict:
    """``leave`` for a live explorer, the same for the walking and the step explorer. ``walking(full)``: like plain walking,
    0..1. New places are added to ``visited`` and ``cov``. The keys are let go before and after."""
    import live

    cam, crop = 0.0, None

    def look():
        nonlocal cam, crop
        full = stream.latest()
        crop = cal.crop(full)
        cam = (ex.heading(crop) + compass.fix()) % 360
        at = loc.locate(rg.look(crop), near=4.0, reach=REACH_PX)
        if at is not None:
            cov.walk(visited[-1], at)
            visited.append(np.asarray(at, float).copy())
        bars = [(cam + ((b[0] + b[2]) / 2 - 0.5) * live.VIEW) % 360 for b in live.healthbar.find(full)]
        return {"health": ex.health(full, cal), "walking": walking(full) >= 0.55, "bars": bars, "pos": at}

    def free(blocked):
        shut = [*walls.near(visited[-1]), *blocked]
        return [w for w in ex.WAYS if ex.look_ahead(crop, w)[1] <= 0.2 and all(apart(w, b) > 22 for b in shut)]

    def go(way):
        keys = [] if way is None else ex.WAYS[round(((way - cam) % 360) / 45) * 45 % 360]
        return send("drive", keys=keys, seconds=1.0 if keys else 0.1, why=f"explore: hit, walk away ({way})")

    def let_go():
        send("key", name="x", why="explore: let go (climbing?)")
        sleep(1.0)

    try:
        go(None)
        return leave(look, go, let_go, clock, sleep, visited[-1], list(visited), free)
    finally:
        go(None)


def told(r) -> str:
    return f"; walked away: {r['why']}" if r["away"] else f"; could not get away: {r['why']}"
