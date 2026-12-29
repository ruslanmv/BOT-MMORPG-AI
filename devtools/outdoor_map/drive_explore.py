"""Explore while walking: the character never stops to look. The helper holds the keys and lets go by itself unless the
explorer renews them (pc_control/host.py "drive"), so a slow or crashed explorer can never leave a key pressed.

    python devtools/outdoor_map/drive_explore.py --calibration <json> --seconds 180 --out <folder> [--memory <path>]

Two to three looks a second from one picture stream: where am I (key pictures), health, plain walking or not, road and water
around. The way is kept unless there is a reason to change it (water ahead, stuck, a wall, a new target, a much better way),
so the camera and the character do not jitter. Stuck and wall are judged continuously over the last 1.5 s of walking.
Rocks: let go and leave towards the nearest road (the same as explore_live). Measured: new squares per minute.
The map of earlier runs, the camera correction and the guard on every short walk are the ones of explore_live.
(2026-12-27: stopping for every look left the character standing more than walking.)
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
import traceback
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "pc_control")]
import calibrate  # noqa: E402
import chest_marker as cm  # noqa: E402
import detect  # noqa: E402
import dead_ends as de  # noqa: E402
import route as routes  # noqa: E402
import explore_live as ex  # noqa: E402
import eyes_guard  # noqa: E402
import foe_watch  # noqa: E402
import memory  # noqa: E402
import modes  # noqa: E402
import prompts as pr  # noqa: E402
import register as rg  # noqa: E402
import teleport as tp  # noqa: E402
from camera import COUNTS_PER_DEGREE  # noqa: E402

sys.path += [
    str(HERE.parent / "survival"),
    str(HERE.parent / "chest_eyes"),
    str(HERE.parent / "chase"),
]
import engine as survival_engine  # noqa: E402
import leave  # noqa: E402
from berth import Berth  # noqa: E402
import live  # noqa: E402
import strategy  # noqa: E402
import survival as sv  # noqa: E402

USED_UP_S, USED_UP = (
    150.0,
    20,
)  # fewer new squares in so many seconds (8 a minute; a fresh area gives 15 to 18): go somewhere else
JUMP_AGAIN_S = (
    60.0  # after a teleport that found no place: other pins are looked at next time
)
CLIMBS, CLIMBS_S = (
    6,
    90.0,
)  # so many climbs within so many seconds: this is no place to walk
FINISH_S = 180.0  # with --stand: at most so long after the end of a run until she is safe or a person is called
LATE_S = 45.0  # at most so much longer than asked for, while somebody is hitting her
TELEPORT_AFTER_S = 90.0  # nothing new this long, even after roads and old trails: jump (a new area gives most in its first minute)
ICONS = HERE.parents[1] / ".dev-data" / "game_sessions" / "map_icons"
JUMP_PX, FASTEST = (
    12.0,
    6.0,
)  # between two looks: at most this far plus so many minimap pixels a second (walking is 2)
PICTURE_S = 2.0
CHECK_S = 8.0  # a target must come 4 pixels closer in this time, or it is given up
LOOK_S = 0.35  # one look every this many seconds at most
RETHINK_S = (
    1.0  # the way is chosen again at most this often, unless something forces it
)
DRIVE_S = 1.2  # the helper lets go if not renewed within this time
HEALTH_FLOOR = ex.HEALTH_FLOOR


def away(target, pos) -> float:
    """How far a target is; infinitely far when there is none."""
    if target is None:
        return math.inf
    return float(np.hypot(*(np.asarray(target) - np.asarray(pos))))


# First live run, 2026-12-27: 12 degrees a look never caught up with a way that changed every 3.8 s (186 turns, 69% sideways).
# Now one whole turn, then the way is kept for a while.
TURN_FROM, TURN_MOST, KEEP_WAY_S = 20.0, 135.0, 3.0  # degrees, degrees, seconds
START_S = 20.0  # lost before this on a new map: begin the map again


def turn_for(way: float, cam: float) -> int:
    """Mouse counts that turn the camera to the way in one go; nothing for a small difference."""
    off = (way - cam + 180) % 360 - 180
    if abs(off) <= TURN_FROM:
        return 0
    return round(max(-TURN_MOST, min(TURN_MOST, off)) * COUNTS_PER_DEGREE)


def keys_for(way: int, cam: int) -> str:
    return ex.WAYS[round(((way - cam) % 360) / 45) * 45 % 360]


def area_name(name, memory) -> str:
    """After a teleport the coordinates begin again: without the area's number, places of two areas look like one."""
    n = tp.Areas(Path(memory).parent / "area.json").area if memory else 0
    return f"{name}-area{n}"


DEAD_ENDS = False  # leave a dead end soon, never aim behind known walls (dead_ends.py); off: not good enough yet (checks/FORK_MEMORY.md)


def used_up(now, news) -> bool:
    """First night: four runs in one area gave 12.6, 6.4, 5.0 and 7.4 new squares a minute, never 90 seconds without one."""
    return now >= USED_UP_S and sum(now - t < USED_UP_S for t in news) < USED_UP


def cam_now(read, compass):
    return (read + compass.fix()) % 360


def remembered(seen, pos, way) -> bool:
    """Did the way eyes call this way closed, here (6 pixels)? The newest answer counts."""
    for p, w, shut in reversed(seen[-600:]):
        if abs((w - way + 180) % 360 - 180) <= 23 and np.hypot(*(p - pos)) <= 6:
            return shut
    return False


def run(a, cal, send, stream, clock=time.perf_counter, sleep=time.sleep) -> dict:
    t_start = clock()
    stand = bool(getattr(a, "stand", False))  # the survival engine decides everything about health and enemies
    floor = survival_engine.FLEE_BELOW if stand else HEALTH_FLOOR
    full, hp0 = ex.first_health_frame(stream, cal, stream.latest())
    if hp0 is None or hp0 < floor:
        send("drive", keys=[], seconds=0.1)
        return {"stopped": ex.recovery_stop(hp0, hp0)}
    ref = ex.Hud.corner(full)
    if ref.std() < 5:
        send("drive", keys=[], seconds=0.1)
        return {"stopped": "cannot verify the walking screen at startup"}
    hud = ex.Hud(ref)
    first = rg.look(cal.crop(full), faint=getattr(a, "faint_marks", False))
    cov, loops, walls, walk = (
        memory.Coverage(),
        memory.Loops(window=10),
        detect.Blocked(),
        detect.Walk(),
    )
    areas = tp.Areas(Path(a.memory).parent / "area.json") if a.memory else None
    if (
        areas is not None
    ):  # after a teleport each area has its own memory: the map of one does not join the next
        a.memory = areas.memory(a.memory)
    loc, mem, visited, history, starts, known = ex.open_map(a.memory, first, cov, walls)
    loc.faint = getattr(a, "faint_marks", False)
    compass, anchor = (
        memory.Compass(),
        None,
    )  # anchor: where, with which keys and camera this straight piece began
    start_cells = len(cov.cells)
    pos = visited[-1].copy()
    log = a.out / "steps.jsonl"
    stuck, recoveries, ms, given_up = {}, [], [], []
    next_jump, jumps, fled_jumps = 0.0, [], []
    next_corner = 0.0

    def keep_end(jump, now):
        """A jump whose walking screen did not come back: what was on the screen then (it stays on the PC)."""
        if not jump["ok"] and not jump["walking"]:
            cv2.imwrite(str(a.out / f"jump_end_{int(now):04d}.jpg"), stream.latest())

    def save_corner(name, full):
        h, w = full.shape[:2]
        cv2.imwrite(str(a.out / name), full[int(h * 0.85) :, int(w * 0.85) :])

    cone_rows, last_cone = 0, -1e9
    # an earlier run found hardly anything new here: jump at once, not after another 150 s (once per run)
    # used up, or only a stop on the way to a waypoint further away: the run begins with a jump
    known_used_up = areas is not None and (areas.area in areas.done or areas.on_the_way)
    # Practice comparison only. No live CLI or connector enables this trial.
    early_roads, hints = getattr(a, "early_roads", False), 0
    paths = getattr(
        a, "paths", False
    )  # a path nearby that leads somewhere new is followed at once
    # road mode: boxed in with a road on the minimap, follow the road out (2026-12-27)
    road = {
        "on": False,
        "since": 0.0,
        "pause": 0.0,
        "end": None,
        "failed": [],
        "taken": 0,
    }
    way = keys = None
    target, target_dist, target_since, target_check, climbs_to_target = (
        None,
        math.inf,
        0.0,
        0.0,
        0,
    )
    bad, misses, steps_back = (
        "",
        0,
        0,
    )  # trouble seen on the last look; looks in a row without a place; steps back so far
    last_think, last_log, why_stop = -1e9, 0.0, "time is up"
    forward = not getattr(a, "still_camera", False)
    non_w = 0
    key_cam = ex.heading(cal.crop(full))
    view, corrected = memory.View(), 0
    restarts, turned_at, drive_ms = 0, -1e9, []
    kept, kept_since, turns, turned_ok, sideways = None, 0.0, 0, 0, 0
    walked = None  # when, where and which way she last walked: a bad picture does not wipe it
    dangers = []  # where health was lost without an enemy in sight
    left_alone = []  # what walking away after a hit did
    defend = getattr(a, "defend", 0) or 0  # who fights back when hit; 0: nobody
    reader = getattr(a, "reader", None)  # reads the levels of enemies
    book = strategy.Book(getattr(a, "book", None)) if defend else None

    # only to places known to be quiet; without the switch every unlocked waypoint will do
    quiet = {"safe": a.safe} if getattr(a, "safe", None) else {}

    def went_down(before, hp) -> str:
        """Hit: get away from there first (owner, 2026-12-27), then end the run."""
        low = f"health is low ({hp}), " if hp < floor else ""
        return f"{low}health went down ({before} -> {hp}): an enemy?" + walk_away()

    def remember_danger() -> None:
        """Health lost and no enemy's bar for 10 seconds: perhaps a fall. The way walked then is closed from there, for later runs
        too (owner, 2026-12-28: never fall to death). Was it an enemy after all, one way too many is closed, no more."""
        now = clock() - t_start
        if walked and now - walked[0] < 5.0 and now - guard.mind.last_enemy > 10.0:
            _, at, went = walked
            walls.add(at, went)
            dangers.append({"pos": [round(float(v), 1) for v in at], "way": went})

    def walk_away() -> str:
        remember_danger()
        r = leave.on_map(ex, rg, stream, cal, send, clock, sleep, loc, cov, visited, walls, compass, hud.score,
                         defend=defend, mine=getattr(a, "level", 0) or 0, reader=reader, book=book, view=view,
                         focus=getattr(a, "focus", False),
                         **({"hurry": leave.JUMP_HURRY_S, "low": leave.JUMP_LOW} if getattr(a, "teleport", False) else {}))  # fmt: skip
        left_alone.append(r)
        with log.open("a") as f:
            f.write(json.dumps({"t": round(clock() - t_start, 1), "walked_away": r}) + "\n")  # fmt: skip
        said = leave.told(r)
        # running does not help (first night, 2026-12-28: 40 s, from 86 to 43 %): the map, and away
        if (
            not r["away"]
            and getattr(a, "teleport", False)
            and areas is not None
            and not any(
                k in r["why"]
                for k in ("refused", "another character", "health are gone")
            )  # fmt: skip
        ):
            jump = tp.go(send, stream.latest, tp.load_icons(ICONS), areas, lambda f: hud.score(f) >= 0.55, sleep, stuck=True, known=True, **quiet)  # fmt: skip
            r["jump"] = jump
            fled_jumps.append(jump["why"])
            with log.open("a") as f:
                f.write(json.dumps({"t": round(clock() - t_start, 1), "teleport": jump, "fled": True}) + "\n")  # fmt: skip
            said += f"; teleported away (area {jump['area']})" if jump["ok"] else f"; teleport failed: {jump['why']}"  # fmt: skip
        return said

    def engine_eyes():
        """What the survival engine needs from the explorer's own instruments."""
        crop = None

        def heading(full):
            nonlocal crop
            crop = cal.crop(full)
            return (view.see(ex.heading_scores(crop)) + compass.fix()) % 360

        def where(full):
            at = loc.locate(loc.look(crop), near=4.0, reach=leave.REACH_PX)
            if at is not None:
                cov.walk(visited[-1], at)
                visited.append(np.asarray(at, float).copy())
            return at

        def free(full):
            shut = walls.near(visited[-1])
            return [w for w in ex.WAYS if ex.look_ahead(crop, w)[1] <= 0.2 and all(leave.apart(w, b) > 22 for b in shut)]  # fmt: skip

        return survival_engine.Eyes(
            stream.latest, lambda f: ex.health(f, cal), hud.score, heading, where, free, seen=lambda f: (view.raw + compass.fix()) % 360,
            can_teleport=lambda: bool(getattr(a, "teleport", False)) and areas is not None)  # fmt: skip

    def engine_jump(_why):
        jump = tp.go(send, stream.latest, tp.load_icons(ICONS), areas, lambda f: hud.score(f) >= 0.55, sleep, stuck=True, known=True, **quiet)  # fmt: skip
        fled_jumps.append(jump["why"])
        with log.open("a") as f:
            f.write(json.dumps({"t": round(clock() - t_start, 1), "teleport": jump, "fled": True}) + "\n")  # fmt: skip
        view.forget()
        if jump["ok"]:
            fled_to.append(f"teleported away from an enemy (area {jump['area']}): explore again from there")  # fmt: skip

    fled_to, engine_busy, before_it = [], False, None
    engine = survival_engine.Engine(engine_eyes(), survival_engine.Hands(send, sleep, view.turned, engine_jump), lambda: clock() - t_start) if stand else None  # fmt: skip

    def jump_from_rocks(now, hp, last_way_out=False) -> str:
        """At most once a minute (``last_way_out``: the run would end otherwise, so at once), with enough health and nobody attacking. Returns why the run ends, or nothing when she stays."""
        nonlocal next_jump
        if not getattr(a, "teleport", False) or areas is None or (now < next_jump and not last_way_out):  # fmt: skip
            return ""
        if hp is None or hp < 0.5 or now - guard.mind.last_loss <= 10.0:
            return ""
        next_jump = now + JUMP_AGAIN_S
        jump = tp.go(send, stream.latest, tp.load_icons(ICONS), areas, lambda f: hud.score(f) >= 0.55, sleep, stuck=True, **quiet)  # fmt: skip
        jumps.append(jump["why"])
        keep_end(jump, now)
        with log.open("a") as f:
            f.write(json.dumps({"t": round(now, 1), "teleport": jump, "stuck": True}) + "\n")  # fmt: skip
        if jump["ok"]:
            return f"teleported to a new area (area {jump['area']}) out of the rocks: explore again from there"
        return "" if jump["walking"] else f"teleport: {jump['why']}; the walking screen is not back"  # fmt: skip

    room = Berth(looks=a.room) if getattr(a, "room", 0) else None
    room_seen = with_bar = judged = 0
    news = []  # when each new square was found
    meetings = getattr(a, "meetings", None)  # pictures of every meeting with an enemy
    diary = getattr(a, "experience", None)  # what she saw, decided, and what came of it (nav_data/experience.py)
    tries = getattr(
        a, "tries", None
    )  # labelled pictures for the obstacle detector (outdoor_obstacles/tries.py)
    guard = live.Live(a.out, ex.look_ahead, lambda f: ex.health(f, cal), lambda f: hud.score(f), fight=getattr(a, "fight", False) and not stand,
                      healer=None if stand else getattr(a, "healer", None), memory=a.out.parent / "fight_costs.json",
                      reader=getattr(a, "reader", None), mine=getattr(a, "level", 0) or 0, t0=t_start,
                      **getattr(a, "mode_says", {}))  # fmt: skip
    avoided, sure_at = -1e9, 0.0
    prompts, last_prompt, last_picture, last_new = 0, -1e9, -1e9, 0.0
    folder = (
        Path(a.calibration).parent / "prompt_kinds"
        if getattr(a, "calibration", None)
        else None
    )
    kinds = detect.load_kinds(folder)
    asked = {k for k in ("chest", "item") if getattr(a, k + "s", False)}
    press = asked & pr.checked(
        folder, kinds
    )  # what may be pressed; every other panel is only collected
    presses, taken, won, after_fight = [], {}, 0, 0
    way_out, got_out, climb_times = memory.WayOut(), 0, []
    seen_ways = []
    watch = foe_watch.FoeWatch(a.out) if getattr(a, "watch_foes", False) else None
    corner, corners = memory.Corner(), getattr(a, "leave_corners", True)  # False only to compare in practice worlds
    dead = de.DeadEnd() if getattr(a, "dead_ends", DEAD_ENDS) else None
    closed = (lambda p, q: de.crosses(walls, p, q)) if dead else None
    probe = de.Probe()
    line = (
        routes.Route.load(a.route) if getattr(a, "route", None) else None
    )  # a drawn route to walk
    line_begun = False
    own = Path(mem) if mem else a.out / "map"  # the map these places belong to
    eyes = getattr(a, "way_eyes", None)  # "is this way closed?", from the picture
    trust_eyes = bool(eyes) and eyes.checked
    opinions = {"asked": 0, "closed": 0, "used": 0}
    heed = eyes_guard.Guard() if eyes else None  # her own trail examines the eyes
    obey = getattr(a, "eyes_guard", False)  # off: it only counts, its practice test was not passed (checks/WAY_EYES_PAIRS.md)
    finds = pr.Finds(own.with_name(own.name + ".finds.jsonl"))
    icon = cm.load(ICONS) if getattr(a, "chest_marker", False) else None
    marker = cm.Follow(icon, own.with_name(own.name + ".markers.jsonl")) if icon is not None else None  # fmt: skip
    farm = None
    if getattr(a, "farm", None) is not None:
        import farm_round

        farm = farm_round.Round(finds, farm_round.places(), own.name, [w.strip() for w in a.farm.split(",") if w.strip()], walls)  # fmt: skip
    looks = None  # pictures that label themselves for the chest detector (devtools/chest_eyes)
    if getattr(a, "looks", None):
        import looks as chest_looks

        looks = chest_looks.Looks(a.out / "looks", area=own.name, fov=a.looks)
    pictures = int(
        getattr(a, "pictures", 0) or 0
    )  # still to save: whole pictures for the check of the health-bar finder
    try:
        unsafe_since = None
        previous_low = chest_turn = False
        frame = low_pictures = 0
        recent = []  # health in the last 15 seconds

        def on_time() -> bool:
            """Time left, or somebody is hitting her: then not yet, she would stand still until the next run (night of 2026-12-28, 05:37:
            two small losses in the last seconds, and 17 % more between two runs)."""
            t = clock() - t_start
            hit = bool(recent) and max(h for _, h in recent) - recent[-1][1] >= 0.02
            return t < a.seconds or (hit and t < a.seconds + LATE_S)

        while on_time():
            t0 = clock()
            full = stream.latest()
            frame += 1
            now = clock() - t_start
            crop = cal.crop(full)
            if engine:  # it looks first, always; while it is busy nothing else sends a key
                act = engine.tick(full)
                now = clock() - t_start
                if act.do != "explore" or act.value == "resume":
                    if not engine_busy:
                        engine_busy, before_it = True, walked
                        if tries:
                            tries.drop()
                        if diary:
                            diary.cut(now)
                    way = keys = anchor = None
                    bad = ""
                    walk.reset()
                    if act.do == "takeover":
                        why_stop = "a person is needed"
                        break
                    if fled_to and act.value == "resume":
                        why_stop = fled_to[-1]
                        break
                    continue
                if engine_busy:  # back to the way she was on: the target and the route were kept
                    engine_busy = False
                    pos, hp0 = visited[-1].copy(), ex.health(full, cal) or hp0
                    if engine.mind.was_fall and before_it and now - before_it[0] < 60.0:
                        _, at, went = before_it  # health went and nobody was ever seen: perhaps a fall, this way is closed
                        walls.add(at, went)
                        dangers.append({"pos": [round(float(v), 1) for v in at], "way": went})  # fmt: skip
                    engine.mind.was_fall = False
            hp, ok = ex.health(full, cal), hud.score(full)
            if engine and hp is not None:
                hp0 = hp  # what it costs is the engine's business
            if (
                pictures > 0 and now - last_picture >= PICTURE_S
            ):  # by the clock, never by what the finder thinks
                (a.out / "pictures").mkdir(exist_ok=True)
                cv2.imwrite(str(a.out / "pictures" / f"{int(now * 10):05d}.png"), full)
                pictures, last_picture = pictures - 1, now
            # Release on the first unsafe frame. Only a second consecutive
            # low reading confirms low health. Unknown breaks that sequence
            # but cannot extend the wait indefinitely by alternating with low.
            low = hp is not None and hp < floor
            if hp is None or low:
                if (
                    low_pictures < 20
                ):  # whole pictures of red or unreadable bars, to check the reader (stay on the PC)
                    low_pictures += 1
                    (a.out / "low_health").mkdir(exist_ok=True)
                    cv2.imwrite(str(a.out / "low_health" / f"{int(now * 10):05d}.png"), full)  # fmt: skip
                if unsafe_since is None:
                    unsafe_since = now
                    send("drive", keys=[], seconds=0.1)
                    guard.pause()
                    if tries:
                        tries.drop()
                    if diary:
                        diary.cut(now)
                    way = keys = anchor = None
                    bad = ""
                    walk.reset()
                if low and previous_low:  # with --stand and a healer this means below 10 %: get away
                    # just hit: get away from there; low for another reason: only stop
                    why_stop = (
                        went_down(hp0, hp)
                        if hp < hp0 - 0.05
                        else f"health is low ({hp}): heal before exploring on"
                    )
                    break
                previous_low = low
                if now - unsafe_since > 1.0:
                    why_stop = "health cannot be read"
                    break
                sleep(LOOK_S)
                continue
            unsafe_since, previous_low = None, False
            if not stand and ex.switched_by_itself(hp0, hp):
                why_stop = (
                    f"the health bar jumped up without healing ({hp0} -> {hp}): the game switched character, "
                    "the one exploring may have fallen"
                )
                remember_danger()
                break
            fell = hp < hp0 - 0.05 and not stand  # the engine has seen it and says "explore"
            recent = [q for q in recent if now - q[0] <= 15.0] + [(now, hp)]
            before = view.jumps
            read = view.see(ex.heading_scores(crop))
            if view.jumps > before and cone_rows < 60 and now - last_cone > 1.0:
                # numbers only, for the question why a reading was not believed (bright ground?)
                cone_rows, last_cone = cone_rows + 1, now
                with (a.out / "cone_jumps.jsonl").open("a") as f:
                    f.write(json.dumps({"t": round(now, 1), "read": round(view.raw), "used": read, "pos": [round(float(v), 1) for v in pos],
                                        "scores": [round(float(v), 1) for v in view.scores]}) + "\n")  # fmt: skip
            cam = (read + compass.fix()) % 360
            mode, s = guard.judge(full, crop, now, cam, misses == 0, walls.near(pos))
            judged, with_bar = judged + 1, with_bar + bool(s.enemies)
            if watch:  # writes down only, nothing acts on it
                watch.look(now, full, cam, hp, ok >= 0.55)
            # an enemy's health bar in sight, nobody has noticed her: another way, and stay away from there for a minute
            seen_one = bool(room and misses == 0 and room.look(now, pos, [(cam + e.bearing) % 360 for e in s.enemies]))  # fmt: skip
            if seen_one:
                room_seen += 1
            if reader and s.enemies:
                reader.look(clock(), full, live.healthbar.find(full))
            if meetings:
                meetings.look(now, full, mode, not guard.fighting, guard.mind.why)
            if looks and ok >= 0.55 and misses == 0:  # only where the place is sure
                looks.look(now, full, cam, pos)
            prompt = detect.f_prompt(
                full
            )  # an interaction panel: a chest is opened, everything else only collected (AUTOLOOT.md)
            if prompt is not None:
                row = detect.prompt_crop(full, prompt)
                kind = detect.prompt_kind(row, kinds)
                here = sum(np.hypot(*(q - pos)) < 10 for q in presses)
                healthy = hp >= 0.6  # a chest can start a fight
                if looks and pr.take(kind) == "chest" and misses == 0:
                    looks.found("chest", now, pos)
                if marker and pr.take(kind) == "chest":
                    marker.arrived(now, pos)
                # never next to an enemy, in a menu, or a third time at one spot
                if (
                    pr.take(kind) in press
                    and mode == sv.EXPLORE
                    # an item is taken also where the place on the small map is unsure (the owner: always pick flowers up);
                    # a chest still needs a sure place
                    and ((ok >= 0.55 and misses == 0) or pr.take(kind) == "item")
                    and here < 2
                    and not fell
                    and (healthy or pr.take(kind) == "item")
                ):
                    finds.note(
                        pr.take(kind),
                        pos,
                        pressed=True,
                        row=row,
                        rows=a.out / "prompts",
                    )
                    if tries:
                        tries.drop()
                    if diary:
                        diary.cut(now)
                    send("drive", keys=[], seconds=0.1)
                    send("key", name="f", why=f"explore: take it ({kind})")
                    presses.append(pos.copy())
                    if farm:
                        farm.took(now, pos)
                    taken[kind] = taken.get(kind, 0) + 1
                    sleep(1.5)
                    way = keys = anchor = None
                    bad = ""
                    walk.reset()
                    continue
                if pr.take(kind) and misses == 0:
                    finds.note(pr.take(kind), pos, row=row, rows=a.out / "prompts")
                if now - last_prompt > 2.0:
                    last_prompt = now
                    (a.out / "prompts").mkdir(exist_ok=True)
                    cv2.imwrite(
                        str(a.out / "prompts" / f"{int(now * 10):05d}.png"), row
                    )
                    prompts += 1
            if (
                guard.count["won"] > won
            ):  # chests often appear now, with an arrow: keep three pictures to learn it (AUTOLOOT.md)
                won, after_fight = guard.count["won"], 3
            if after_fight:
                after_fight -= 1
                (a.out / "after_fight").mkdir(exist_ok=True)
                cv2.imwrite(
                    str(a.out / "after_fight" / f"{int(now * 10):05d}.jpg"),
                    cv2.resize(full, (1280, 720)),
                )
            if not fell and guard.may_heal(hp, now):
                hp0 = guard.heal(send, sleep, stream.latest, now) or hp0
                view.forget()
                way = keys = anchor = None
                bad = ""
                walk.reset()
                continue
            if guard.fighting:
                if mode in (sv.LOOK, sv.FIGHT, sv.ESCAPE, sv.STOP):
                    if tries:
                        tries.drop()
                    if diary:
                        diary.cut(now)
                    view.forget()  # it turns the camera itself
                    why = guard.act(
                        mode,
                        s,
                        cam,
                        send,
                        sleep,
                        keys_for,
                        lambda w: ex.Guard(stream, cal, w, None, None),
                    )
                    if why:
                        why_stop = why
                        break
                    way = keys = anchor = None
                    bad = ""
                    hp0 = hp  # survival mode judges the cost of a fight
                    walk.reset()
                    continue
                if (
                    mode == sv.AVOID and s.enemies and now - avoided > 2.0
                ):  # as if a wall stood there
                    avoided = now
                    walls.add(pos, round((cam + s.enemies[0].bearing) / 45) * 45 % 360)
                    way, target = None, None
            # trouble must be there on two looks in a row (one flash is not a fight); the character stands still meanwhile
            trouble = "health" if fell else "not walking" if ok < 0.55 else ""
            if diary and trouble:
                diary.event(now, "hurt" if trouble == "health" else "let_go")
            if tries and trouble == "health":
                tries.drop()
            elif tries and trouble:
                tries.look(now, full, None, 0, pos, walking=False)
            if trouble and trouble != bad:
                bad, keys, anchor = trouble, None, None
                send("drive", keys=[], seconds=0.1)
                walk.reset()
                sleep(LOOK_S)
                continue
            bad = trouble
            if trouble == "health":
                why_stop = went_down(hp0, hp)
                break
            if trouble:  # climbing a rock (or swimming, a menu): let go, leave towards the nearest road
                cv2.imwrite(str(a.out / f"not_walking_{int(now):04d}.jpg"), cv2.resize(full, (640, 360)))  # fmt: skip
                # steps.jsonl only gets a row when the walking check has passed, so the scores that failed are kept here,
                # with the skill corner in full size (it stays on the PC)
                save_corner(f"not_walking_{int(now):04d}_corner.png", full)
                scores = [round(float(ok), 3)]
                tried, left, climbed_at = (
                    [way if way is not None else 0],
                    False,
                    pos.copy(),
                )
                for n in range(4):
                    send("key", name="x", why="explore: let go (climbing?)")
                    sleep(1.0)
                    full = stream.latest()
                    if alarm := ex.recovery_stop(hp0, ex.health(full, cal)):
                        break
                    c2 = cal.crop(full)
                    # the last try: turn round and walk the way we came
                    out = ex.escape_way(c2, tried) if n in (1, 2) or (n == 0 and not trust_eyes) else (tried[0] + 180) % 360
                    tried.append(out)
                    send("hold", keys=keys_for(out, view.see(ex.heading_scores(c2)) + compass.fix()), seconds=1.2 if n < 3 else 2.0,
                         why=f"explore: leave the rock ({out} degrees)", watch=ex.Guard(stream, cal, out, None, hp0))  # fmt: skip
                    sleep(0.3)
                    full = stream.latest()
                    if alarm := ex.recovery_stop(hp0, ex.health(full, cal)):
                        break
                    scores.append(round(float(hud.score(full)), 3))
                    if scores[-1] >= 0.55:
                        left = True
                        break
                with (a.out / "not_walking.jsonl").open("a") as f:
                    f.write(json.dumps({"t": round(now, 1), "scores": scores, "left": left}) + "\n")  # fmt: skip
                if not left:
                    recoveries.append(False)
                    # no way out on foot: jump away once (first night run, 2026-12-28)
                    if not alarm and (said := jump_from_rocks(now, hp, True)):
                        why_stop = said
                        break
                    if alarm and engine:  # hurt on the rock: the engine takes over with the next look
                        way = keys = anchor = None
                        bad = ""
                        walk.reset()
                        continue
                    if alarm:
                        why_stop = alarm
                        if "health went down" in alarm or "health is low" in alarm:
                            why_stop += walk_away()
                        break
                    send("key", name="x", why="explore: let go (climbing?)")
                    why_stop = "could not leave the rocks in four tries (or swimming, a menu, a fight)"
                    break
                back = loc.locate(loc.look(cal.crop(full)), wide=True)
                recoveries.append(back is not None)
                if back is None:
                    why_stop = "lost after leaving the rocks: the place could not be found again"
                    break
                cov.walk(pos, back)
                pos, sure_at = back, clock() - t_start
                visited.append(pos.copy())
                if way is not None:
                    walls.add(climbed_at, way, bump=True)  # her own trail ends at the rock, it never leads over it
                    stuck[way] = stuck.get(way, 0) + 3
                climbs_to_target += 1
                climb_times.append(now)
                corner.hit(now, pos)
                # first night: 17 climbs in 2.6 minutes and 9 new squares; a new area has no old trail to go back on
                if sum(now - c < CLIMBS_S for c in climb_times) >= CLIMBS:
                    if said := jump_from_rocks(now, hp):
                        why_stop = said
                        break
                if target is not None and (climbs_to_target >= 2 or n == 3):
                    given_up, target = (given_up + [target])[-12:], None
                way = keys = anchor = None
                bad = ""
                walk.reset()
                continue
            reach = JUMP_PX + FASTEST * (now - sure_at)
            seen_map = loc.look(crop)
            at = loc.locate(
                seen_map, wide=misses > 0, near=4.0 + 2 * misses, reach=reach
            )
            if at is None:
                # one bad picture is not the end: stand still and look again, then one short step back onto known ground
                misses += 1
                if tries:
                    tries.drop()
                if diary:
                    diary.cut(now)
                send("drive", keys=[], seconds=0.1)
                keys = anchor = None
                walk.reset()
                if forward and misses in (1, 3):
                    # the same picture again would fail again: turn, so that the view cone uncovers other marks
                    back = (key_cam - read + 180) % 360 - 180
                    turn = max(-45, min(45, back)) if abs(back) > 15 else 35
                    if misses == 3:
                        turn = -60
                    send("mouse", dx=round(turn * COUNTS_PER_DEGREE), dy=0, why="explore: look at the map from another side")  # fmt: skip
                    view.turned(turn)
                    sleep(0.2)
                if (
                    misses >= 3 + forward
                    and now < START_S
                    and restarts < 2
                    and not history
                    and (fresh := loc.look(crop)).des is not None
                    and len(fresh.xy) >= 20  # a readable map picture
                ):  # a new map, just begun: hardly moved, so begin it again from this picture (practice area 614)
                    loc.keys, loc.pos = [(fresh, pos.copy())], pos.copy()
                    restarts, misses, sure_at = restarts + 1, 0, now
                    seen_ways.clear()  # places of the old map
                    if heed:
                        heed.forget()
                    way = None
                    continue
                if misses >= 3 + forward or (misses == 2 and steps_back >= 3 and not forward):  # fmt: skip
                    recoveries.append(False)
                    why_stop = "the minimap could not be matched: lost"
                    break
                if misses == 2 and way is not None and steps_back < 3:
                    out = (way + 180) % 360
                    if ex.look_ahead(crop, out)[1] <= 0.2:  # never back into water
                        steps_back += 1
                        send("hold", keys=keys_for(out, read + compass.fix()), seconds=1.5,
                             why="explore: a step back to known ground", watch=ex.Guard(stream, cal, out, hud, hp0))  # fmt: skip
                sleep(LOOK_S)
                continue
            if misses:
                recoveries.append(True)
                misses = 0
            new_cells = cov.walk(pos, at) if np.hypot(*(at - pos)) > 0.3 else 0
            last_new = now if new_cells else last_new
            news += [now] * int(new_cells)
            pos, sure_at = at, now
            visited.append(pos.copy())
            looping = (
                loops.add(new_cells) if new_cells or len(visited) % 3 == 0 else False
            )
            # The bright view cone turns with the camera and hides other marks each time: keep a picture of this place from
            # this side too, or a turn right after the start gets lost (pretend world 3).
            if forward and abs((read - key_cam + 180) % 360 - 180) >= 30:
                loc._keep(seen_map, at.copy())
                key_cam = read
            if keys:
                walk.add(now, pos, cv2.resize(full, (160, 90)))
                turned = anchor and abs((read - anchor[2] + 180) % 360 - 180) > 25
                if anchor is None or anchor[1] != keys or turned:
                    anchor = (pos.copy(), keys, read)
                elif (
                    np.hypot(*(d := pos - anchor[0])) > 2.5
                ):  # a straight piece: did the keys lead where they should?
                    went = math.degrees(math.atan2(d[0], -d[1])) % 360
                    key_way = next(k for k, v in ex.WAYS.items() if v == keys)
                    if now - last_cone < 5.0:  # and where the camera really looked
                        with (a.out / "cone_jumps.jsonl").open("a") as f:
                            f.write(json.dumps({"t": round(now, 1), "walked": round(went), "real": round((went - key_way - compass.fix()) % 360), "used": read}) + "\n")  # fmt: skip
                    if view.walked(key_way + compass.fix(), went):
                        read = round(view.cam)  # it had been read wrongly
                        corrected += 1
                    else:
                        compass.add(key_way, anchor[2], went)
                    anchor = (pos.copy(), keys, read)
            seen = walk.judge()
            if seen["why"] == "walking" and not seen["stuck"] and ok >= 0.55:
                hud.learn(full, frame=frame)
            if tries:
                cam = (read + compass.fix()) % 360
                ahead = ex.look_ahead(crop, way)[1] if way is not None else 0.0
                tries.look(
                    now, full, keys, cam, pos, seen["stuck"], seen["wall"], water=ahead
                )
            if marker:
                was = marker.active
                may = hp >= 0.6 and mode == sv.EXPLORE and not s.enemies and not way_out.active  # fmt: skip
                marker.look(now, full, pos, cam, may, len(climb_times))
                chest_turn = marker.active != was  # begun or over: choose the way anew
            # think again: on a timer, or at once when something forces it
            force = (
                way is None
                or keys is None
                or seen["stuck"]
                or looping
                or chest_turn
                or (target is not None and away(target, pos) < 15)
            )
            wet = way is not None and ex.look_ahead(crop, way)[1] > 0.2
            said = eyes.advice(full) if eyes and trust_eyes and way is not None else None
            if heed:
                heed.walked(pos)
                checked = heed.hear(said, pos, cam_now(read, compass))
                said = checked if obey else said
            for s_, v in said['ways'].items() if said else ():
                seen_ways.append((pos.copy(), (cam_now(read, compass) + s_) % 360, bool(v['says_closed'])))
            warned = bool(said) and any(v['says_closed'] and abs((cam_now(read, compass) + s_ - way + 180) % 360 - 180) <= 23 for s_, v in said['ways'].items())
            force = force or seen_one or wet or warned
            # The camera has just turned to this way: walk it for a moment. Only trouble changes it, never a slightly better idea.
            close = bool(farm) and farm.close(pos)
            held = forward and turned_ok and now - turned_at < KEEP_WAY_S and not close
            if (
                held
                and way is not None
                and keys
                and not (wet or seen_one or seen["stuck"] or warned)
            ):
                force, last_think = chest_turn, now
            # On a drawn route a wall counts only when this way was held the whole window: just turned round looks like
            # standing still too, and a wall that is not there blocks the plan around the rocks (route.py).
            if seen["wall"] and way is not None and (not line or now - kept_since >= walk.rules.window_s):  # fmt: skip
                walls.add(pos, way, bump=True)
                if dead:
                    dead.wall(now, pos)
            # A route can need the same compass direction just beyond a rock.
            # React to a stall now. Only the position-specific wall survives the turn.
            if line:
                stuck.clear()
            if seen["stuck"] and way is not None:
                side = round(way / 45) * 45 % 360
                stuck[side] = stuck.get(side, 0) + 1.5
                corner.hit(now, pos)
                if farm:
                    farm.bump_at = now
            if force or now - last_think >= RETHINK_S:
                last_think = now
                in_corner = corners and corner.caught(now, pos)
                # farming: a round to things she met before; whatever keeps her alive or gets her free comes first
                on_round = False
                if farm:
                    on_round = farm.on(now, pos, history + visited, [*starts, len(history)],
                                       hp >= 0.6 and mode == sv.EXPLORE and not s.enemies and not way_out.active and not (marker and marker.active),
                                       a.seconds - now)  # fmt: skip
                    round_to = farm.target(now, pos) if on_round else None
                    on_round = round_to is not None
                    if on_round:
                        last_new = now  # known ground is meant: she is not boxed in, and needs no teleport
                if (
                    target is not None
                    and not way_out.active
                    and now - target_check >= CHECK_S
                ):
                    near = float(np.hypot(*(target - pos)))
                    if (
                        near > target_dist - 4
                    ):  # no closer than CHECK_S ago: behind rock or water
                        given_up, target = (given_up + [target])[-12:], None
                    target_dist, target_check = near, now
                if (
                    looping and target is not None
                ):  # going in circles: not the same target again
                    given_up, target = (given_up + [target])[-12:], None
                if (
                    getattr(a, "teleport", False)
                    and areas is not None
                    and (
                        now - last_new > TELEPORT_AFTER_S
                        or used_up(now, news)
                        or known_used_up
                    )
                    and now >= next_jump
                    and mode == sv.EXPLORE  # nobody near
                    and not s.enemies
                    and now - guard.mind.last_loss > 10.0
                    and hp is not None
                    and hp >= 0.5
                ):  # walking found nothing new for minutes: jump to a waypoint in a new area
                    if not areas.on_the_way:
                        if now >= 60.0:
                            areas.brought((len(cov.cells) - start_cells) * 60 / now)
                        areas.used_up()
                    began_used_up = known_used_up
                    known_used_up = areas.on_the_way = False
                    next_jump = now + JUMP_AGAIN_S
                    send("drive", keys=[], seconds=0.1)
                    jump = tp.go(
                        send,
                        stream.latest,
                        tp.load_icons(ICONS),
                        areas,
                        lambda f: hud.score(f) >= 0.55,
                        sleep,
                        **({"move_map": True} if getattr(a, "move_map", False) else {}),
                        **quiet,
                    )
                    jumps.append(jump["why"])
                    keep_end(jump, now)
                    with log.open("a") as f:
                        f.write(
                            json.dumps({"t": round(now, 1), "teleport": jump}) + "\n"
                        )
                    if jump["ok"]:
                        why_stop = f"teleported to a new area (area {jump['area']}): explore again from there"
                        break
                    if began_used_up and jump["walking"] and jump["why"].startswith(tp.NO_WAY):  # fmt: skip
                        # 5 minutes in old ground bring nothing (05:14 the same night): whoever started the run uses a statue
                        why_stop = "used up, and no waypoint leads out: a statue is needed"  # fmt: skip
                        break
                    if not jump["walking"]:  # no walking key into a map or a menu
                        why_stop = (
                            f"teleport: {jump['why']}; the walking screen is not back"
                        )
                        break
                    walk.reset()
                boxed_in = (
                    now - last_new > 60
                )  # nothing new for a minute: head far away (2026-12-27: stuck in a camp)
                if dead and not on_round and not way_out.active and not probe.active and dead.here(now, pos, news):  # fmt: skip
                    probe.begin(now, pos, history + visited)
                    given_up = (given_up + ([target] if target is not None else []))[-12:]  # fmt: skip
                    target = None
                # Boxed in with a road in sight: follow the road out, first (a road is walkable by design).
                rs = None
                if boxed_in and not way_out.active and not probe.active and now >= road["pause"]:  # fmt: skip
                    rs = ex.road_step(crop, pos, history + visited, road["failed"])
                elif paths and not on_round and not way_out.active and not probe.active and now >= road["pause"] and not s.enemies and mode == sv.EXPLORE:  # fmt: skip
                    rs = ex.path_step(crop, pos, history + visited, road["failed"], road["end"] if road["on"] else None)
                fruitless = now - max(road["since"], last_new) > 20 if paths else now - road["since"] > 45  # fmt: skip
                if rs is not None and road["on"] and fruitless:
                    road["failed"] = (road["failed"] + [road["end"]])[
                        -8:
                    ]  # 45 s on the road and nothing new
                    road["pause"], rs = now + 30, None
                if rs is not None:
                    if not road["on"]:
                        road.update(on=True, since=now)
                        road["taken"] += 1
                    road["end"] = rs[1]
                    target, target_since, target_check = rs[0], now, now
                    target_dist = away(target, pos)
                else:
                    road["on"] = False
                if in_corner and road["on"] and not on_round:  # the path led into it: another one, later
                    road["failed"] = (road["failed"] + [road["end"]])[-12:]
                    road["on"], road["pause"], target = False, now + 10, None
                # boxed in, or climbing again and again: leave along the own old trails to the edge of the unknown
                if (
                    not road["on"]
                    and not probe.active
                    and not line
                    and (boxed_in or in_corner or sum(now - c < 60 for c in climb_times) >= 3)
                ):
                    way_out.begin(now, pos, history + visited, cov, *((de.worth(cov, walls), de.PER_PX) if dead else ()))  # fmt: skip
                if way_out.active:
                    target, target_since, target_check = (
                        way_out.target(now, pos),
                        now,
                        now,
                    )
                    target_dist = away(target, pos)
                    if way_out.arrived > got_out:
                        got_out, last_new = (
                            way_out.arrived,
                            now,
                        )  # arrived: explore from here
                if probe.active and not way_out.active:
                    target = probe.target(now, pos, walls, history + visited)
                    target_since, target_check = now, now
                    target_dist = away(target, pos)
                probing = probe.active and target is not None
                if line:
                    if not line_begun:
                        line.begin(pos)
                        line_begun = True
                    target = line.target(now, pos, routes.rocks_of(walls))
                    if target is None:
                        send("drive", keys=[], seconds=0.1)
                        why_stop = "arrived: the end of the route"
                        break
                    target_since, target_check, last_new = now, now, now
                    target_dist = away(target, pos)
                elif on_round:
                    target, target_since = round_to, now
                    target_check, target_dist = now, away(target, pos)
                if marker and marker.active and not line:
                    target, target_since = marker.target(pos), now
                    target_check, target_dist = now, away(target, pos)
                elif chest_turn and not line:
                    target = None
                if (
                    target is None
                    or (
                        away(target, pos) < 15
                        and not line
                        and not way_out.active
                        and not road["on"]
                        and not probing
                        and not on_round
                    )
                    or now - target_since > (15 if boxed_in else 40)
                ):
                    target = ex.frontier(
                        crop,
                        pos,
                        history + visited,
                        given_up,
                        far_first=boxed_in,
                        closed=closed,
                    )
                    target_since, target_check, climbs_to_target = now, now, 0
                    target_dist = away(target, pos)
                aim = (
                    None
                    if target is None
                    else math.degrees(
                        math.atan2(target[0] - pos[0], -(target[1] - pos[1]))
                    )
                    % 360
                )
                cam = (read + compass.fix()) % 360
                doubt, says = [], eyes.advice(full) if eyes else None
                if says is not None:
                    opinions["asked"] += 1
                    opinions["closed"] += sum(bool(v["says_closed"]) for v in says["ways"].values())
                    if heed and trust_eyes and obey:  # her own trail is free, whatever they say
                        says = heed.hear(says, pos, cam, learn=False) or {"ways": {}}
                    # it judges the way the camera looks and 45 degrees to either side, nothing behind
                    doubt = [
                        round((cam + side) / 45) * 45 % 360
                        for side, v in says["ways"].items()
                        if v["says_closed"]
                    ]
                    if not trust_eyes:
                        doubt = []
                    opinions["used"] += len(doubt)
                doubt = sorted(set(doubt) | {w for w in ex.WAYS if remembered(seen_ways, pos, w)}) if trust_eyes and not (obey and heed.quiet) else doubt
                hint = None
                if (
                    early_roads
                    and not line
                    and not boxed_in
                    and not way_out.active
                    and not looping
                    and not seen["stuck"]
                    and not wet
                    and not s.enemies
                    and mode == sv.EXPLORE
                    and now >= road["pause"]
                ):
                    hint = ex.early_road(
                        crop, pos, history + visited, road["failed"] + given_up, way
                    )
                    hints += hint is not None
                best = ex.choose(
                    crop,
                    pos,
                    cov,
                    cam,
                    way,
                    aim,
                    stuck,
                    walls,
                    boxed=(boxed_in or way_out.active or probing or on_round or bool(marker and marker.active)) and not line,  # fmt: skip
                    follow=line is not None,
                    doubt=doubt,
                    road_hint=hint,
                    room=(lambda ways: room.keep(now, pos, ways)) if room else None,
                )
                if best is None:
                    send("drive", keys=[], seconds=0.1)
                    why_stop = "water close by on every way"
                    break
                if way is None or force or best[1] != way:
                    way = best[1]
                exact = marker.way if marker and marker.active else None
                if exact is None and (on_round or paths and road["on"]):
                    exact = aim
                if exact is not None:
                    # nothing against it: walk exactly there. Eight ways would circle round a chest and zigzag along a path.
                    straight = round(exact) % 360
                    off = abs((straight - best[1] + 180) % 360 - 180)
                    wide = 23
                    if (
                        exact is aim
                        and not (walls.danger if on_round else walls.blocked)(pos, straight)
                        and (not stuck.get(round(straight / 45) * 45 % 360)
                             or on_round and now - farm.bump_at > 1.5)
                    ):
                        wide = 181 if on_round else 91  # back over known ground is fine; a path is made for walking: its line wins over a slightly better idea
                    if room and room.towards(now, pos, straight):
                        wide = (
                            -1
                        )  # an enemy that way: keeping away wins over any path or chest
                    if any(abs((q - straight + 180) % 360 - 180) <= 23 for q in doubt):
                        wide = -1
                    if off <= wide and ex.look_ahead(crop, straight)[1] <= 0.2:
                        way = straight
                keys = keys_for(way, cam)
                if seen["stuck"]:
                    walk.reset()
            # Hold the compass direction, never the keys from before a turn.
            # On the first turn we cannot know if the helper supports it.
            # Recompute on the very next look, even during KEEP_WAY_S.
            more = {}
            if way != kept:
                kept, kept_since = way, now
            if forward and now > kept_since:  # the way stood on two looks in a row
                cam = (read + compass.fix()) % 360
                keys = keys_for(way, cam)
                if not close and (turn := turn_for(way, cam)):
                    more = {"turn": turn}
                    # it turns quickly: at once the keys for the view after the turn, if this helper can turn at all
                    after = turn / COUNTS_PER_DEGREE if turned_ok else 0
                    keys = keys_for(way, cam + after)
                    turns += 1
            t_drive = clock()
            r = send("drive", keys=keys, seconds=DRIVE_S, why=f"explore: walk {way} degrees", **more)  # fmt: skip
            drive_ms.append((clock() - t_drive) * 1000)
            if not r.get("ok"):
                why_stop = f"the helper refused: {r.get('error')}"
                break
            if r.get("turned"):
                view.turned(r["turned"] / COUNTS_PER_DEGREE)
                turned_ok += 1
                turned_at, anchor = now, None
                walk.reset()  # only an actual turn interrupts wall evidence
            walked = (now, pos.copy(), way) if keys else walked
            non_w += keys != "w"
            sideways += abs((way - read - compass.fix() + 180) % 360 - 180) > 45
            ms.append((clock() - t0) * 1000)
            if diary:
                diary.look(now, full, crop, (read + compass.fix()) % 360, pos, way, keys, health=hp, detect=seen["why"],
                           target=None if target is None else [round(float(v), 1) for v in target], squares=len(cov.cells))  # fmt: skip
            if now - last_log >= 1.0:
                last_log = now
                row = {"t": round(now, 1), "way": way, "camera": read, "camera_fix": compass.fix(), "keys": keys, "at": [round(float(pos[0]), 1), round(float(pos[1]), 1)],
                       "squares": len(cov.cells), "loop": looping, "health": hp, "walking_hud": round(ok, 2), "detect": seen["why"],
                       "target": None if target is None else [round(float(v), 1) for v in target], "road": road["on"]}  # fmt: skip
                with log.open("a") as f:
                    f.write(json.dumps(row) + "\n")
                # twice a minute a look while the small map says she moves, to compare the failed ones with
                if (
                    now >= next_corner
                    and seen["why"] == "walking"
                    and not seen["stuck"]
                ):
                    next_corner = now + 30.0
                    save_corner(f"walking_{int(now):04d}_corner.png", full)
            sleep(max(0.0, LOOK_S - (clock() - t0)))
    except Exception as e:  # noqa: BLE001 - whatever happens, the run's memory and summary are kept (2026-12-27)
        why_stop = f"error: {type(e).__name__}: {e}"
        (a.out / "error.txt").write_text(traceback.format_exc())
    why_person = ""
    try:
        if engine:  # whatever ended the run: never while she is attacked
            if "refused" in why_stop:
                engine.hands.refused = why_stop
            ended = engine.finish(FINISH_S)
            if ended != "safe":
                why_person = ended
                why_stop += f"; {ended}"
                print("\a*** " + ended + " ***", file=sys.stderr, flush=True)
        send("drive", keys=[], seconds=0.1)
    except Exception as e:  # noqa: BLE001 - the helper is gone: driven keys end by themselves; the memory must still be saved
        why_stop += f" (the helper did not answer: {type(e).__name__})"
    ex.save_map(mem, loc, visited, history, starts, walls)
    s = memory.summary(visited, cov, (clock() - t_start) / 60, recoveries, ms)
    # "recoveries" counts both: every rock she got off, and every time the small map was unreadable for a moment
    s["climbs"] = len(climb_times)
    s["lost_health_unseen"] = dangers
    s["map_lost_moments"] = max(0, len(recoveries) - len(climb_times))
    s["survival"] = guard.count | {
        "fighting": guard.fighting,
        "owner_decided": guard.owner_decided,
        "mode": getattr(a, "mode", None),
    }
    if watch:
        s["foes_watched"] = watch.says()
    s["enemies"] = {"looks": judged, "looks_with_a_bar": with_bar, "turned_away": room_seen}  # fmt: skip
    s["prompts_seen"], s["taken"] = prompts, taken
    if farm:
        s["farming"] = farm.count
    if marker:
        s["chest_marker"] = marker.count
    elif getattr(a, "chest_marker", False):
        s["chest_marker"] = "off: no picture of the marker on this PC"
    s["map_begun_again"] = restarts
    s["teleport_tries"] = (
        jumps  # one reason each; pins that were no quiet place are remembered in area.json
    )
    s["teleports"] = {"tried": len(jumps) + len(fled_jumps), "worked": sum(j == "teleported" for j in jumps + fled_jumps)}  # fmt: skip
    s["camera"] = {
        "forward": forward,
        "turns": turns,
        "jumps_not_believed": view.jumps,
        "corrected_by_walking": corrected,
        "helper_ms": [round(float(np.percentile(drive_ms, q))) for q in (50, 95)]
        if drive_ms
        else None,
        "helper_can_turn": bool(turned_ok)
        if turns
        else None,  # False: restart the helper once
        "looks_sideways": round(sideways / max(1, len(ms)), 2),
        "non_w_share": round(non_w / max(1, len(ms)), 3),
    }
    if engine:
        s["engine"] = engine.says()
        s["needs_person"] = why_person or None
    if left_alone:
        s["walked_away"] = left_alone
    if eyes:
        s["way_eyes"] = opinions | {
            "only_watching": not trust_eyes,
            "guard_on": obey,
            "guard_would_stop": heed.times,
            "walked_ways_called_closed": heed.caught,
            "closed_share": round(
                opinions["closed"] / max(1, 3 * opinions["asked"]), 2
            ),  # of the 3 ways in each picture  # fmt: skip
        }
    if looks:
        s["chest_looks"] = looks.close()
    s["routes_out"] = {
        "taken": way_out.taken,
        "arrived": way_out.arrived,
        "given_up": len(way_out.failed),
    }
    s["dead_ends"] = dead.found if dead else None
    s["side_ways"] = {"begun": probe.begun, "tried": probe.tries, "went_on": probe.out} if dead else None  # fmt: skip
    s["route"] = line.report() if line else None
    s["roads"] = {"taken": road["taken"], "given_up": len(road["failed"])}
    if early_roads:
        s["roads"]["hints"] = hints
    s["new_squares_this_run"] = len(cov.cells) - start_cells
    s["new_squares_per_minute"] = round(
        s["new_squares_this_run"] / max(s["minutes"], 1e-6), 1
    )
    if areas is not None and s["minutes"] >= 1.0 and "teleported" not in why_stop:
        areas.brought(s["new_squares_per_minute"])
    if areas is not None and s["minutes"] >= USED_UP_S / 60 and s["new_squares_per_minute"] * USED_UP_S / 60 < USED_UP and "teleported" not in why_stop:  # fmt: skip
        areas.used_up()  # the next run begins with a jump
    s["area"], s["area_used_up"] = (areas.area, areas.area in areas.done) if areas is not None else (None, None)  # fmt: skip
    return {"stopped": why_stop, "memory": known, "looks": len(ms), **s}


EYES = HERE.parents[1] / ".dev-data" / "outdoor_obstacles"


def eyes_approved(weights, folder: Path = EYES) -> bool:
    """May the way eyes steer? Three files must name exactly these weights: passed.json (their picture test, written by the training),
    looked_at.json and looked_at_sides.json (50 "closed" and 50 "open" answers of real walks each, looked at by a person, 40 right
    of each: straight ahead, and 45 degrees to either side). The first alone was not enough: with it the pairs of 2026-12-28 went
    against them. Straight ahead alone is not enough either: in practice it kept 40 % of the gain (rocky/README.md).
    Or, since the owner's yes of 2026-12-29, walked.json in place of the two looked-at ones: judged by what happened on walks recorded
    after the training, ahead and to the sides (outdoor_obstacles/walked.py)."""
    import hashlib

    try:
        sha = hashlib.sha256(Path(weights).read_bytes()).hexdigest()

        def said(name):
            f = Path(folder) / name
            x = json.loads(f.read_text()) if f.exists() else {}
            return x if x.get("pass") is True and x.get("sha256") == sha else None

        if not said("passed.json"):
            return False
        walked = said("walked.json")
        if walked and len(walked["ways"]) == 2 and all(w["pass"] is True for w in walked["ways"].values()):  # fmt: skip
            return True
        ahead, sides = said("looked_at.json"), said("looked_at_sides.json")
        return bool(ahead and sides) and ahead.get("ways") == "straight ahead" and sides.get("ways", "").startswith("45 degrees")  # fmt: skip
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def way_eyes(weights: str, folder: Path = EYES):
    """The advice of devtools/outdoor_obstacles. ``checked``: these weights may steer, not only watch."""
    sys.path.append(str(HERE.parent / "outdoor_obstacles"))
    import torch
    from advice import Advice

    # small networks get slower with many threads: 128 ms on the PC's 24 (2026-12-28), 15 ms on 1 to 4 here
    torch.set_num_threads(min(4, torch.get_num_threads()))
    eyes = Advice(weights)
    eyes.checked = eyes_approved(weights, folder)
    return eyes


def main(argv=None) -> int:
    from host import send

    import live_record

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--calibration", required=True)
    ap.add_argument("--seconds", type=float, default=180)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--memory")
    ap.add_argument("--exe", default="GenshinImpact.exe")
    ap.add_argument(
        "--faint-marks",
        action="store_true",
        help="look for marks on the small map that hardly stand out too (pretend worlds: the same place from another side is known in 131 of 144 tries, 107 without)",
    )
    ap.add_argument(
        "--mode",
        choices=sorted(modes.MODES),
        help="exploration, farming, berserker or levelup (modes.py); never switches fighting on by itself",
    )
    ap.add_argument(
        "--fight",
        action="store_true",
        help="requires the enemy-bar check and 50 reviewed watch-only encounters",
    )
    ap.add_argument(
        "--looks",
        type=float,
        metavar="DEGREES",
        help="keep small pictures for the chest detector (stay on this PC); the picture's width in degrees",
    )
    ap.add_argument(
        "--way-eyes",
        type=way_eyes,
        metavar="WEIGHTS",
        help="ask a network whether the way ahead is closed; only watches until its test on this game's pictures has passed",
    )
    ap.add_argument("--eyes-guard", action="store_true", help="the way eyes lose their say while they call walked ground closed; practice only, not passed")  # fmt: skip
    ap.add_argument(
        "--chests",
        action="store_true",
        help="open chests with F (only after prompts.py check has passed)",
    )
    ap.add_argument(
        "--paths",
        action="store_true",
        help="follow a path on the small map as soon as one nearby leads somewhere new, along its real line",
    )
    ap.add_argument(
        "--farm",
        nargs="?",
        const="",
        metavar="ITEMS",
        help='walk a round to things met before, for example --farm "Cor Lapis, Mint"; without names: everything there is to pick up',
    )
    ap.add_argument(
        "--chest-marker",
        action="store_true",
        help="go to the chest marker on the screen for up to 40 s (opens nothing by itself, that is --chests)",
    )
    ap.add_argument(
        "--items",
        action="store_true",
        help="pick up things on the ground with F (only after prompts.py check has passed)",
    )
    ap.add_argument(
        "--teleport",
        action="store_true",
        help="when walking finds nothing new for minutes, teleport to an unlocked waypoint in a new area (big map)",
    )
    ap.add_argument(
        "--move-map",
        action="store_true",
        help="with --teleport: move the big map to find waypoints further away (helper version 5)",
    )
    ap.add_argument(
        "--room",
        type=int,
        choices=(0, 1, 2),
        default=0,
        help="leave room for enemies: after a health bar on so many looks in a row take another way (0: off)",
    )
    ap.add_argument(
        "--quiet-places",
        action="store_true",
        help="with --teleport: read the name on the teleport panel and jump only to places on the quiet list",
    )
    ap.add_argument(
        "--pictures",
        type=int,
        default=0,
        help="save up to so many whole pictures (one in 2 s), to check the health-bar finder",
    )
    ap.add_argument(
        "--route",
        type=Path,
        help="walk this drawn line (route.py) instead of exploring; ends when the end is reached",
    )
    ap.add_argument(
        "--healer",
        type=int,
        choices=(1, 2, 3, 4),
        help="team slot of a healer: heals below half health, in peace",
    )
    ap.add_argument(
        "--still-camera",
        action="store_true",
        help="walk sideways and backwards instead of turning the camera towards the way (as before 2026-12-28)",
    )
    ap.add_argument(
        "--defend",
        type=int,
        choices=(1, 2, 3, 4),
        help="team slot of the fighter: when hit, fight if the chance is good, else run; if running fails, fight back",
    )
    ap.add_argument(
        "--stand",
        action="store_true",
        help="the survival engine decides (survival/supervisor.py; the owner's rule, 2026-12-29): fight above 40 %% health, heal and shield down to "
        "10 %%, get away below, then explore on. Team: Keqing, Jean, Noelle, Barbara in slots 1 to 4. --defend, --healer and --fight say nothing then",
    )
    ap.add_argument(
        "--focus",
        action="store_true",
        help="with --defend: one enemy at a time, the weakest first; back away when hit",
    )
    ap.add_argument(
        "--level", type=int, help="the fighter's level, needed for --defend"
    )
    ap.add_argument(
        "--meetings",
        action="store_true",
        help="keep up to 5 pictures of every meeting with an enemy, to judge with meeting_review/review.py",
    )
    ap.add_argument(
        "--watch-foes",
        action="store_true",
        help="write down everybody the enemy finders of devtools/foes see (foes.jsonl) and keep 60 pictures of red marks; nothing acts on it",
    )
    ap.add_argument(
        "--tries",
        metavar="AREA",
        help="keep labelled pictures for the obstacle detector; the name of this map",
    )
    ap.add_argument(
        "--experience",
        action="store_true",
        help="keep what she saw, decided and what came of it, for training (private, <run folder>/experience)",
    )
    a = ap.parse_args(argv)
    a.mode_says = modes.apply(a, a.mode)
    if (a.level is not None and not 1 <= a.level <= 100) or (bool(a.defend) != bool(a.level) and not (a.stand and not a.defend)):  # fmt: skip
        ap.error("--defend SLOT and --level N (1 to 100) belong together; --stand takes a level alone")
    cal = calibrate.Calibration.load(a.calibration)
    cal.need_confirmed()  # only the owner confirms: calibrate.py confirm <json>
    a.out.mkdir(parents=True, exist_ok=True)
    if a.experience:
        sys.path.append(str(HERE.parent / "nav_data"))
        from experience import Experience

        a.experience = Experience(a.out / "experience")
    if a.tries:
        sys.path.insert(0, str(HERE.parent / "outdoor_obstacles"))
        from tries import Tries

        a.tries = Tries(a.out / "tries", area_name(a.tries, a.memory))
    if a.meetings:
        sys.path.insert(0, str(HERE.parent / "meeting_review"))
        from keep import Keeper

        a.meetings = Keeper(HERE.parents[1] / ".dev-data" / "meetings", run=a.out.name)
    a.reader = None
    if a.quiet_places:
        sys.path.append(str(HERE.parent / "genshin_finder"))
        import places

        ocr = HERE.parents[1] / ".dev-data" / "venv-ocr"
        a.safe = places.outside(next((p for p in (ocr / "Scripts" / "python.exe", ocr / "bin" / "python") if p.exists()), "no-reader"))  # fmt: skip
    if a.defend:
        import levels

        a.reader = levels.Reader(a.out / "levels")
        a.book = HERE.parents[1] / ".dev-data" / "enemy_eyes" / "fights.jsonl"
    stream = live_record.Stream(a.exe, cal)
    try:
        result = run(a, cal, send, stream)
        if a.meetings:
            result["meetings_kept"] = a.meetings.close()
        if a.tries:
            result["tries"] = a.tries.close()
        if a.experience:
            result["experience"] = a.experience.close()
    finally:
        send("drive", keys=[], seconds=0.1)
        if a.meetings:
            a.meetings.close()  # also after an error
        if a.reader:
            a.reader.close()
        stream.close(a.out / "recording", layout=cal.layout)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
