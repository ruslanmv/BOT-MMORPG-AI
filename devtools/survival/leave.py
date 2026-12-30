"""Hit while fighting is off: walk away first, then end the run. Never attacks, never heals, never opens anything.

The owner asked for it on 2026-12-27 (fighting back only with ``defend``, off by default): until then the run stopped and the character stood beside the enemy.
Which way: away from every enemy health bar in sight; with none in sight (it may be behind the camera) back along the own trail,
because that ground is known. Never towards water or a known wall. An enemy follows for a while, so it goes FAR_PX away, then
stands and watches; hit or followed again, it goes on. It ends after LONGEST_S at the latest, and at once when the health cannot be read, the character changed, or the walking screen is gone.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import NamedTuple

import numpy as np

sys.path.append(str(Path(__file__).resolve().parent.parent / "outdoor_map"))
from camera import COUNTS_PER_DEGREE as COUNTS  # noqa: E402

LOOK_S, STUCK_S, QUIET_S, WATCH_S, ENOUGH_S, LONGEST_S = 0.1, 1.2, 3.0, 4.0, 20.0, 40.0
FAR_PX = 20.0  # about 10 seconds of running on the minimap
REACH_PX = 24.0  # so far it can have come since the last sure place
TRAIL_PX = 12.0  # how far back on the trail it looks for a direction
SPRINT_S, REST_S = 3.0, 3.5  # sprint in bursts, so that the stamina comes back (from the game's known numbers, not measured)
READ_S = 3.5  # standing still to read its level; unknown by then: run
# with a teleport as the other way out; passed 40 pretend hours (devtools/chase/README.md): 2.3 -> 0.1 characters fallen an hour, with room for enemies
JUMP_HURRY_S, JUMP_LOW = 6.0, 0.5
HURRY_S = 12.0  # still being hit after so long: running does not help, fight back if that is switched on
FIGHT_S, CALM_S, WEAK = 40.0, 5.0, 0.35
SKILL_S, BURST_S = 12.0, 20.0  # between two tries: when they are ready is not read yet
HIT = 0.025  # a smaller drop is only an unsteady reading
CHANGED = 0.2  # health jumps up by itself: another character came in, this one fainted


class Rule(NamedTuple):
    """When a fight ends, and when the healer comes in during it."""

    weak: float = WEAK  # with less health than this the fighter gets away
    hits_left: int = 3  # so many of the hardest hits so far must still fit in, else away
    seconds: float = FIGHT_S
    heal: float = 0.0  # below this the healer comes in for a moment, in the middle of the fight; 0: never
    always: bool = False  # fight also when the level is not known or there are many; only one known to be far above is left


CAREFUL = Rule()
# The owner, 2026-12-29: "I approve fight is important. The health below 10 ok fleet meanwhile fight", and yes to healing at 40 %.
STAND = Rule(weak=0.10, hits_left=0, seconds=120.0, heal=0.40, always=True)
HEAL_AGAIN_S, HEALER_LOW = 15.0, 0.25  # the healer herself is that low: she goes back out at once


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


def leave(look, go, let_go, clock, sleep, pos, visited, free_ways, longest=LONGEST_S, hurry=None, low=0.0) -> dict:
    """``look()`` -> dict(health, walking, bars, pos): one fresh picture; ``pos`` None when the place is unknown.
    ``go(way)`` -> dict(ok): keeps running a compass way for a moment, None stands still. ``let_go()`` drops from a rock.
    ``free_ways(blocked)`` -> compass ways without water or a known wall, for the last picture.
    ``hurry``: after so many seconds it gives up if it is still being hit (then it can fight back).
    ``low``: below this health it stops running at once, for when there is a better way out, such as a teleport."""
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
        hp = s["health"]
        if hp is None and not s["walking"]:  # a menu, a cutscene, or it fell: press nothing
            unread += 1
            go(None)
            way = None
            if unread >= 3:
                return end(False, "the walking screen and the health are gone")
            sleep(0.2)
            continue
        unread = 0
        # Unreadable while it can walk: keep running. First live try, 2026-12-27: it let go here, and the enemy went on hitting.
        if hp is None or (before is not None and hp < before - HIT):
            last_loss = now
        if hp is not None:
            if before is not None and hp > before + CHANGED:
                return end(False, "another character came in: this one may have fainted")
            before = hp
            if hp < low:
                return end(False, "health is low")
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
        if now - start >= longest or (hurry and now - start >= hurry and now - last_loss < 3.0):
            return end(False, "health cannot be read" if hp is None else "still in sight or still losing health")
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


def apart_signed(a, b) -> float:
    return (a - b + 180) % 360 - 180


def toward(s, other):
    """Where to look for somebody who is not in the picture: the red arrow that needs the smallest turn, else ``other``."""
    return min(s.get("arrows") or [other], key=abs)


def face(look, send, clock, sleep, camera, level, keep=None) -> dict:
    """Turn until the enemy is in sight (it is often behind the camera), then wait a moment for its level, but not while
    it hits: health lower on two looks in a row ends the wait. The last look.
    ``keep(bars, turn)``: keep moving past the enemy, and turn the camera meanwhile: standing there is being hit."""

    def turn(degrees, bars, why):
        if keep is None:
            send("mouse", dx=round(degrees * COUNTS), dy=0, why=why)
        else:
            keep(bars, degrees)

    s = look()
    for _ in range(5):  # all the way round: the picture shows about 80 degrees
        if s["bars"] or not s["walking"]:
            break
        turn(toward(s, 70), [], "explore: hit, where is the enemy?")
        sleep(0.3)
        s = look()
    start, hp0, low = clock(), s["health"], 0
    while s["bars"] and s["walking"] and level() is None and clock() - start < READ_S and low < 2:
        side = min(((b - camera() + 180) % 360 - 180 for b in s["bars"]), key=abs)
        if abs(side) > 15 or keep:
            turn(side if abs(side) > 15 else 0, s["bars"], "explore: look at the enemy")
        sleep(0.2)
        s = look()
        if s["health"] is not None:
            low = low + 1 if hp0 is not None and s["health"] < hp0 - 0.025 else 0
            hp0 = s["health"] if hp0 is None else hp0
    return s


def fight_back(look, send, clock, sleep, slot, camera, need=0.0, keep=None, focus=None, ways=None, go=None, rule=CAREFUL, healer=0) -> dict:
    """Only when the owner switched it on: by plan (``strategy.py``) or as the last resort. The fighter comes in, uses the skill once and
    hits what is in sight. ``need``: with less health than this the fight does not begin. Ends when nobody is in sight and nothing is lost for CALM_S, when the fighter gets weak, or after FIGHT_S.
    First done by hand on the PC, 2026-12-27: shield and 8 hits, and the enemy was gone.
    ``focus``: combat/focus.py chooses the enemy and the next move (``ways()``: free ways from straight ahead, ``go(way)``: a compass way);
    when to stop is decided here in both cases.
    ``rule``: CAREFUL or STAND. ``healer``: her team slot, for a rule that heals during the fight."""
    def moving(seconds):  # the fighter needs a moment to come in: past the enemy, not standing next to it
        for _ in range(round(seconds / 0.2) if keep else 0):
            keep(look()["bars"], 0)
            sleep(0.2)
        if not keep:
            sleep(seconds)

    start = clock()
    clicks = turns = blind = dark = 0
    hardest = 0.0  # the most one hit took: three more of them must fit in
    send("drive", keys=[], seconds=0.1)
    send("key", name=str(slot), why="explore: cannot get away, the fighter comes in")
    moving(1.2)
    send("key", name="e", why="explore: the fighter's skill")
    moving(1.0)
    quiet, before, first, most = clock(), None, None, 0
    hit_at = clock()
    skilled = bursted = clock()  # the skill was just used; the burst is not tried at once
    touched, widest = False, 0.0  # proof that something was hit: she lost health after a click, or the enemy's bar got shorter
    life, tries = None, 0  # hits in a row that took nothing from the target: too far away
    spent, heals, healed_at, no_help = 0.0, 0, -math.inf, 0  # health lost in all; what healing gave back does not hide it

    def heal():
        """The healer comes in, uses skill and burst while moving past the enemy, and the fighter comes back. She is never left out there:
        very low, or without a health bar (fallen: no key into that window), and she is not used again in this fight."""
        nonlocal healer, before, quiet, hit_at, healed_at, heals, no_help
        had, healed_at = before, clock()
        send("key", name=str(healer), why="explore: fight, the healer comes in")
        moving(1.1)
        hers = [look()["health"] for _ in range(2)]
        if hers == [None, None]:
            healer = 0
            return False
        if max(h for h in hers if h is not None) >= HEALER_LOW:
            for name, wait in (("e", 0.9), ("q", 1.6)):
                send("key", name=name, why="explore: fight, heal")
                moving(wait)
        else:
            healer = 0
        for _ in range(2):  # the game may refuse a second switch within a second
            send("key", name=str(slot), why="explore: fight, the fighter is back")
            moving(1.1)
        now = look()["health"]
        heals += 1
        no_help = 0 if now is not None and had is not None and now >= had + 0.03 else no_help + 1
        if no_help >= 2:
            healer = 0
        before, quiet, hit_at = now, clock(), clock()
        return True

    def end(why):
        return {"end": why, "lost": None if first is None or before is None else round(spent if heals else first - before, 3), "heals": heals, "enemies": most, "clicks": clicks, "seconds": round(clock() - start, 1), "health": before, "health_start": first, "touched": touched}

    while clock() - start < rule.seconds:
        s = look()
        now, hp = clock(), s["health"]
        blind = 0 if s["walking"] or hp is not None else blind + 1
        if blind >= 3:
            return end("the screen is gone")
        dark = dark + 1 if hp is None and s["walking"] else 0
        if dark >= 5 and first is not None:  # a bar that was readable and is not any more is most often a red one
            return end("too weak")
        if hp is not None:
            spent += max(0.0, before - hp) if before is not None else 0.0
            if before is not None and hp < before - HIT:
                quiet, hardest, hit_at = now, max(hardest, before - hp), now
                touched |= clicks > 0
            before = hp
            first = hp if first is None else first
            if hp < max(rule.weak, rule.hits_left * hardest) + (0.01 if rule.hits_left else 0.0) or (not clicks and hp < need):
                return end("too weak")
            if healer and hp < rule.heal and s["walking"] and now - healed_at >= HEAL_AGAIN_S:
                if not heal():
                    return end("the healer has fallen")
                continue
        if blind:
            sleep(0.2)
            continue
        bar = max((b[2] - b[0] for b in s["boxes"] or ()), default=0.0)
        widest = max(widest, bar)
        touched |= clicks > 0 and 0 < bar < 0.8 * widest
        if focus:
            focus.see(now, s["boxes"] or focus.near(s["short"]))
            if focus.foes:
                quiet, most = now, max(most, len(focus.foes))
            elif now - quiet >= CALM_S:
                return end("nobody left")
            if s.get("arrows"):  # somebody has noticed her: the fight is not over
                quiet = now
            # a hit proves that somebody is there, also before the first click: the opening skill can leave a bar too short to be believed,
            # and then she turned round and round next to the enemy (found with combat/stand_test.py, 2026-12-29)
            do, v = focus.act(now, now - hit_at < 1.0 and (clicks > 0 or hardest > 0), ways(), now - skilled >= SKILL_S, now - bursted >= BURST_S, tries < 3)
            wait = 0.35
            if do == "search":
                v = toward(s, v)
            if do in ("turn", "search"):
                if do == "search" and keep and now - hit_at < 3.0:
                    keep([], v)
                else:
                    q = send("mouse", dx=round(v * COUNTS), dy=0, why=f"explore: fight, {do}")
                focus.turned(v)
                wait = 0.1 if do == "turn" else 0.4
            elif do in ("walk", "dash"):
                q = go(camera() + v, do == "dash")
                tries, wait = 0, 0.3
            elif do in ("skill", "burst"):
                q = send("key", name="e" if do == "skill" else "q", why=f"explore: fight, {do}")
                skilled, bursted = (now, bursted) if do == "skill" else (skilled, now)
                wait = 0.8
            else:
                q = send("click", x=640, y=400, image_width=1280, why="explore: fight back (left click)")
                clicks += 1
                t = focus.foes.get(focus.target)
                now_life = None if t is None else (t.id, round(t.life, 2))
                tries, life = (tries + 1 if now_life == life else 0), now_life
            if do != "search" and not q.get("ok"):
                return end(f"the helper refused: {q.get('error')}")
            sleep(wait)
            continue
        if not s["bars"]:
            if s.get("arrows"):
                quiet, turns = now, min(turns, 7)
            if now - quiet >= CALM_S:
                return end("nobody left")
            if turns < 8:  # it may be behind: look around
                turns += 1
                if keep and now - hit_at < 3.0:  # still being hit: look for it on the move
                    keep([], toward(s, 70))
                else:
                    send("mouse", dx=round(toward(s, 70) * COUNTS), dy=0, why="explore: where is the enemy?")
            sleep(0.4)
            continue
        quiet, turns, most = now, 0, max(most, len(s["bars"]))
        side = min(((b - camera() + 180) % 360 - 180 for b in s["bars"]), key=abs)
        if abs(side) > 8:
            send("mouse", dx=round(side * COUNTS), dy=0, why="explore: turn towards the enemy")
            sleep(0.1)
        r = send("click", x=640, y=400, image_width=1280, why="explore: fight back (left click)")
        if not r.get("ok"):
            return end(f"the helper refused: {r.get('error')}")
        clicks += 1
        if clicks % 3 == 0:  # hits push it away: a short step after it
            send("hold", keys="w", seconds=0.3, why="explore: a step towards the enemy")
        sleep(0.35)
    return end("time is up")


def on_map(ex, rg, stream, cal, send, clock, sleep, loc, cov, visited, walls, compass, walking, defend=0, mine=0, reader=None, book=None, view=None, focus=False, hurry=None, low=0.0, rule=CAREFUL, healer=0) -> dict:
    """``leave`` for a live explorer, the same for the walking and the step explorer. ``walking(full)``: like plain walking,
    0..1. New places are added to ``visited`` and ``cov``. The keys are let go before and after. ``defend``: team slot of the one who
    fights back; 0 (the default): never fight. ``mine``: that one's level, ``reader``: levels.Reader, ``book``: strategy.Book.
    ``focus``: fight with combat/focus.py: one enemy at a time, the weakest first, back away when hit.
    ``hurry``, ``low``: see ``leave``; for when there is another way out, such as a teleport.
    ``rule``, ``healer``: see ``fight_back``. With STAND the red arrows around her say where to look.
    ``view``: memory.View, which follows the camera; without it every picture is read alone."""
    import live
    import judge  # noqa: E402
    import red_arrows

    # the evening makes bars darker: believed only while a red arrow or a fresh loss says that somebody is there. Not measured yet.
    DIM = live.healthbar.Bar(least_light=110)
    SHORT = live.healthbar.Bar(short=0.008, wide=1.2)  # believed only next to an enemy already known

    cam, crop, last_hp, lost_at = 0.0, None, None, clock()
    really_send = send

    def send(what, **k):
        r = really_send(what, **k)
        if what == "mouse" and view and r.get("ok"):
            view.turned(k["dx"] / COUNTS)
        return r

    def look():
        nonlocal cam, crop, last_hp, lost_at
        full = stream.latest()
        crop = cal.crop(full)
        seen = view.see(ex.heading_scores(crop)) if view else ex.heading(crop)
        cam = (seen + compass.fix()) % 360
        at = loc.locate(loc.look(crop), near=4.0, reach=REACH_PX)
        if at is not None:
            cov.walk(visited[-1], at)
            visited.append(np.asarray(at, float).copy())
        found, hp = live.healthbar.find(full), ex.health(full, cal)
        pointed = red_arrows.arrows(full) if rule.always and not found else []
        if hp is not None:
            lost_at = clock() if last_hp is not None and hp < last_hp - HIT else lost_at
            last_hp = hp
        if rule.always and not found and (pointed or clock() - lost_at < 4.0):
            found = live.healthbar.find(full, DIM)
        if reader:
            reader.look(clock(), full, found)
        bars = [(cam + ((b[0] + b[2]) / 2 - 0.5) * live.VIEW) % 360 for b in found]
        return {"health": hp, "walking": walking(full) >= 0.55, "bars": bars, "pos": at, "boxes": found, "arrows": pointed, "short": live.healthbar.find(full, SHORT) if focus and not found else []}

    def free(blocked):
        shut = [*walls.near(visited[-1]), *blocked]
        return [w for w in ex.WAYS if ex.look_ahead(crop, w)[1] <= 0.2 and all(apart(w, b) > 22 for b in shut)]

    def go(way, turn=0):
        keys = [] if way is None else ex.WAYS[round(((way - cam - turn) % 360) / 45) * 45 % 360]
        if keys and (clock() - t0) % (SPRINT_S + REST_S) < SPRINT_S:
            keys += "+shift"
        more = {"turn": round(turn * COUNTS)} if turn else {}
        r = send("drive", keys=keys, seconds=1.0 if keys else 0.1, why=f"explore: hit, walk away ({way})", **more)
        if r.get("turned") and view:
            view.turned(r["turned"] / COUNTS)
        if turn and r.get("ok") and not r.get("turned"):  # an older helper, or no key held
            send("mouse", dx=round(turn * COUNTS), dy=0, why="explore: hit, where is the enemy?")
        return r

    def ways():
        return [round(apart_signed(w, cam)) for w in free([])]

    def step(way, dash):
        keys = ex.WAYS[round(((way - cam) % 360) / 45) * 45 % 360] + ("+shift" if dash else "")
        return send("drive", keys=keys, seconds=0.4, why=f"explore: fight, {'back away' if dash else 'a step'}")

    going = None

    def keep(bars, turn=0):
        """Move on past the enemy while something else is being done; no free way: stay."""
        nonlocal going
        rel = {round(apart_signed(w, cam)): w for w in free([])}
        side = min((apart_signed(b, cam) for b in bars), key=abs, default=None)
        now = None if going is None else round(apart_signed(going, cam))
        step = judge.sidestep(side, list(rel), now=now)
        going = None if step is None else rel.get(step, going)
        go(going, turn)

    def let_go():
        send("key", name="x", why="explore: let go (climbing?)")
        sleep(1.0)

    t0 = clock()  # no letting go first: the first look already picks the way out
    try:
        def run(hurry=None):
            return leave(look, go, let_go, clock, sleep, visited[-1], list(visited), free, hurry=hurry, low=low)

        def level():
            return reader.level(clock()) if reader else None

        if not defend:
            return run(hurry)
        import strategy
        from focus import Focus

        book = book or strategy.Book()
        s = face(look, send, clock, sleep, lambda: cam, level, keep)
        plan, why, need = strategy.decide(level(), mine, len(s["bars"]), book)
        if rule.always and plan == "run" and not (level() is not None and mine and level() - mine > strategy.FAR_ABOVE):
            plan, why, need = "fight", f"the owner's rule (would have run: {why})", 0.0
        r = {} if plan == "fight" and s["walking"] else run(HURRY_S)
        r["plan"] = f"{plan}: {why}"
        if r.get("away") or any(k in r.get("why", "") for k in ("gone", "refused", "another character")):
            return r
        n = level()
        r["fought"] = f = fight_back(look, send, clock, sleep, defend, lambda: cam, need if plan == "fight" and not rule.always else 0.0, keep, Focus(50 / 1280) if focus else None, ways, step, rule, healer)
        # nobody in sight and nothing hit: she lost sight of it, which says nothing about what such a fight costs
        if f["clicks"] and f["lost"] is not None and (f["touched"] or f["end"] != "nobody left"):
            book.add(None if n is None or not mine else n - mine, f["enemies"], f["lost"], f["end"] == "nobody left",
                     way="focus" if focus else "today", seconds=f["seconds"], health_start=f["health_start"])
        if f["end"] in ("too weak", "time is up") or f["end"] == "the healer has fallen":
            f["away_after"] = run()["away"]
        return {**r, "away": f["end"] == "nobody left" or f.get("away_after", False), "why": f"fought back: {f['end']}"}
    finally:
        go(None)


def told(r) -> str:
    return f"; walked away: {r['why']}" if r["away"] else f"; could not get away: {r['why']}"
