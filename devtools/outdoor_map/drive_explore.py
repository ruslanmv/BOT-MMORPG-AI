"""Explore while walking: the character never stops to look. The helper holds the keys and lets go by itself unless the
explorer renews them (pc_control/host.py "drive"), so a slow or crashed explorer can never leave a key pressed.

    python devtools/outdoor_map/drive_explore.py --calibration <json> --seconds 180 --out <folder> [--memory <path>]

Two to three looks a second from one picture stream: where am I (key pictures), health, plain walking or not, road and water
around. The way is kept unless there is a reason to change it (water ahead, stuck, a wall, a new target, a much better way),
so the camera and the character do not jitter. Stuck and wall are judged continuously over the last 1.5 s of walking.
Rocks: let go and leave towards the nearest road (the same as explore_live). Measured: new squares per minute.
(2026-12-27: stopping for every look left the character standing more than walking.)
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
sys.path[:0] = [str(HERE), str(HERE.parent / "pc_control")]
import calibrate  # noqa: E402
import detect  # noqa: E402
import explore_live as ex  # noqa: E402
import memory  # noqa: E402
import register as rg  # noqa: E402

LOOK_S = 0.35  # one look every this many seconds at most
RETHINK_S = (
    1.0  # the way is chosen again at most this often, unless something forces it
)
DRIVE_S = 1.2  # the helper lets go if not renewed within this time
FRAME_W = 1920  # the game picture's width as the stream delivers it
HEAL_BELOW = 0.5  # with a healer in the team: heal below this share of health
HEALTH_FLOOR = 0.3  # below this share of health the explorer always stops (falls add up over runs, 2026-12-27)


def away(target, pos) -> float:
    """How far a target is; infinitely far when there is none (2026-12-27: while a route was followed there was briefly no
    target, and measuring it ended the run)."""
    return (
        math.inf
        if target is None
        else float(np.hypot(*(np.asarray(target) - np.asarray(pos))))
    )


def keys_for(way: int, cam: int) -> str:
    return ex.WAYS[round(((way - cam) % 360) / 45) * 45 % 360]


def heal(send, slot: int, back: int = 1) -> None:
    """Switch to the team's healer, use the skill and the burst (the burst heals everyone; pressed when not ready it does
    nothing), and switch back. Measured 2026-12-27 with Barbara in slot 4: Keqing went from 34% to 75% health."""
    send("drive", keys=[], seconds=0.1)
    send("key", name=str(slot), why="explore: switch to the healer")
    time.sleep(1.2)
    send("key", name="e", why="explore: the healer's skill")
    time.sleep(1.0)
    send("key", name="q", why="explore: the healer's burst (heals the team)")
    time.sleep(3.0)
    send("key", name=str(back), why="explore: back to the explorer")
    time.sleep(1.5)


def fight(cal, send, stream, ref, bars, hp, out) -> dict:
    """Stop and attack (a left click: the game aims at the nearest enemy) until no enemy bar is seen and no health is lost
    for a moment; walk away when health falls fast or gets near the floor. Single player only; nothing else is pressed."""
    send("drive", keys=[], seconds=0.1)
    start_hp = hp if hp is not None else 1.0
    quiet, last, side = 0, start_hp, None
    for k in range(16):  # about 8 seconds
        if bars:  # turn towards the enemy and step closer when it is not in front (2026-12-27: a slime behind a rock
            # was attacked from afar 7 times over, 8 s each); 1 mouse count is about 1 picture pixel at 1280 wide
            bx = (bars[0][0] + bars[0][2] / 2) * 1280 / FRAME_W
            if abs(bx - 640) > 80:
                send(
                    "mouse",
                    dx=int(bx - 640),
                    dy=0,
                    why="explore: turn towards the enemy",
                )
            send("hold", keys="w", seconds=0.5, why="explore: step towards the enemy")
        send(
            "click",
            x=640,
            y=400,
            image_width=1280,
            why="explore: attack the enemy (left click)",
        )
        time.sleep(0.35)
        full = stream.latest()
        now_hp = ex.health(full, cal)
        bars = detect.enemy_bars(full)
        if bars:
            side = (
                "left" if bars[0][0] + bars[0][2] / 2 < full.shape[1] / 2 else "right"
            )
        if now_hp is not None and (
            now_hp < HEALTH_FLOOR + 0.05 or now_hp < start_hp - 0.15
        ):
            away = "s+d" if side == "left" else "s+a"
            send(
                "hold",
                keys=away,
                seconds=4.0,
                why="explore: walk away from the enemy (health)",
            )
            if k == 0:
                cv2.imwrite(str(out / "retreat.jpg"), cv2.resize(full, (640, 360)))
            return {"outcome": "retreated", "health": now_hp, "attacks": k + 1}
        losing = now_hp is not None and last is not None and now_hp < last - 0.008
        last = now_hp if now_hp is not None else last
        quiet = 0 if (bars or losing) else quiet + 1
        if quiet >= 4 and ex.normal(full, ref) >= 0.55:
            return {"outcome": "cleared", "health": now_hp, "attacks": k + 1}
    return {
        "outcome": "cleared" if quiet else "still fighting",
        "health": last,
        "attacks": 16,
    }


def run(a, cal, send, stream) -> dict:
    t_start = time.perf_counter()
    full = stream.latest()
    h, w = full.shape[:2]
    ref = cv2.cvtColor(
        full[int(h * 0.88) : int(h * 0.97), int(w * 0.88) : int(w * 0.97)],
        cv2.COLOR_BGR2GRAY,
    )
    first, hp0 = rg.look(cal.crop(full)), ex.health(full, cal)
    cov, loops, walls, walk = (
        memory.Coverage(),
        memory.Loops(window=10),
        detect.Blocked(),
        detect.Walk(),
    )
    visited, history, known = [np.zeros(2)], [], "new"
    mem = Path(a.memory) if a.memory else None
    loc = memory.Localizer(first)
    if mem and mem.with_suffix(".npz").exists():
        old_loc = memory.Localizer.load(mem.with_suffix(".npz"))
        old_loc.pos = old_loc.keys[-1][1]
        at = old_loc.locate(first)
        if at is not None:
            loc = old_loc
            history, old_walls = memory.load_state(mem.with_suffix(".json"))
            for p, q in zip(history, history[1:]):
                cov.walk(p, q)
            for p, wy in old_walls:
                walls.add(p, wy)
            visited, known = (
                [at],
                f"found in the memory of earlier runs ({len(cov.cells)} squares known)",
            )
        else:
            known = "not found in the memory: a new frame"
    start_cells = len(cov.cells)
    pos = visited[-1].copy()
    log = a.out / "steps.jsonl"
    stuck, recoveries, ms, given_up = {}, [], [], []
    fights, last_hp, lost_looks, heals, last_heal = [], hp0, 0, 0, -1e9
    prompts, last_prompt, presses, taken = 0, -1e9, [], {}
    route, last_route_try, routes, climb_times = [], -1e9, 0, []
    ignore_bars_until = -1e9
    kinds = (
        detect.load_kinds(Path(a.calibration).parent / "prompt_kinds")
        if getattr(a, "calibration", None)
        else {}
    )
    last_new = 0.0
    way = keys = None
    target, target_dist, target_since, climbs_to_target = None, math.inf, 0.0, 0
    last_think, last_log, why_stop = -1e9, 0.0, "time is up"
    try:
        while time.perf_counter() - t_start < a.seconds:
            t0 = time.perf_counter()
            full = stream.latest()
            now = time.perf_counter() - t_start
            crop = cal.crop(full)
            hp, ok = ex.health(full, cal), ex.normal(full, ref)
            # an enemy: its red bar in the picture, or health lost since the last look
            bars = detect.enemy_bars(full)
            hit = hp is not None and last_hp is not None and hp < last_hp - 0.008
            last_hp = hp if hp is not None else last_hp
            if bars and not hit and now < ignore_bars_until:
                bars = []  # an enemy we could not reach and that does not hurt us: leave it for now
            if bars or hit:
                result = fight(cal, send, stream, ref, bars, hp, a.out)
                fights.append(result)
                if (
                    result["outcome"] == "still fighting"
                    and result["health"] is not None
                    and hp is not None
                    and result["health"] >= hp - 0.01
                ):
                    ignore_bars_until = (
                        now + 45
                    )  # out of reach and harmless: explore on
                if (
                    result["outcome"] == "cleared"
                ):  # chests often appear now, with a pointer: keep pictures to learn it
                    (a.out / "after_fight").mkdir(exist_ok=True)
                    for k in range(3):
                        cv2.imwrite(
                            str(a.out / "after_fight" / f"{int(now):04d}_{k}.jpg"),
                            cv2.resize(stream.latest(), (1280, 720)),
                        )
                        time.sleep(0.7)
                last_hp = result["health"]
                if result["outcome"] == "retreated":
                    why_stop = f"retreated from an enemy (health {result['health']})"
                    break
                way = keys = None
                walk.reset()
                continue
            # interaction panels: press F on known icons only (chests; items once examples exist); others are collected
            prompt = detect.f_prompt(full)
            if prompt is not None:
                row = detect.prompt_crop(full, prompt)
                kind = detect.prompt_kind(row, kinds)
                tries = [t for t in presses if np.hypot(*(t - pos)) < 10]
                if kind and not kind.startswith("never_") and len(tries) < 2:
                    send("drive", keys=[], seconds=0.1)
                    send("key", name="f", why=f"explore: take it ({kind})")
                    presses.append(pos.copy())
                    taken[kind] = taken.get(kind, 0) + 1
                    time.sleep(1.5)
                    way = keys = None
                    walk.reset()
                    continue
                if now - last_prompt > 2.0:
                    last_prompt = now
                    (a.out / "prompts").mkdir(exist_ok=True)
                    cv2.imwrite(
                        str(a.out / "prompts" / f"{int(now * 10):05d}.png"), row
                    )
                    prompts += 1
            at = loc.locate(rg.look(crop))
            if (
                at is None
            ):  # enemy markers can hide the ground for a moment: lost only after 5 looks in a row
                lost_looks += 1
                send("drive", keys=[], seconds=0.1)
                if lost_looks >= 5:
                    why_stop = "the minimap could not be matched: lost"
                    break
                continue
            lost_looks = 0
            new_cells = cov.walk(pos, at) if np.hypot(*(at - pos)) > 0.3 else 0
            if new_cells:
                last_new = now
            pos = at
            visited.append(pos.copy())
            looping = (
                loops.add(new_cells) if new_cells or len(visited) % 3 == 0 else False
            )
            if keys:
                walk.add(now, pos, cv2.resize(full, (160, 90)))
            seen = walk.judge()
            if (
                getattr(a, "healer", None)
                and hp is not None
                and hp < HEAL_BELOW
                and now - last_heal > 20
            ):
                heal(send, a.healer)
                heals, last_heal = heals + 1, now
                hp0 = last_hp = ex.health(stream.latest(), cal)
                way = keys = None
                walk.reset()
                continue
            if hp is not None and hp < HEALTH_FLOOR:
                send("drive", keys=[], seconds=0.1)
                why_stop = f"health is low ({hp}): heal before exploring on"
                break
            if hp is not None and hp0 and hp < hp0 - 0.05:
                send("drive", keys=[], seconds=0.1)
                why_stop = f"health went down ({hp0} -> {hp}): an enemy?"
                break
            if (
                ok < 0.55
            ):  # climbing a rock (or swimming, a menu): stop, let go, leave towards the nearest road
                send("drive", keys=[], seconds=0.1)
                cv2.imwrite(
                    str(a.out / f"not_walking_{int(now):04d}.jpg"),
                    cv2.resize(full, (640, 360)),
                )
                tried, left, climbed_at = (
                    [way if way is not None else 0],
                    False,
                    pos.copy(),
                )
                for _ in range(3):
                    send("key", name="x", why="explore: let go (climbing?)")
                    time.sleep(1.0)
                    c2 = cal.crop(stream.latest())
                    out = ex.escape_way(c2, tried)
                    tried.append(out)
                    send("hold", keys=keys_for(out, ex.heading(c2)), seconds=1.2, why=f"explore: leave the rock towards the road ({out} degrees)")  # fmt: skip
                    time.sleep(0.3)
                    full = stream.latest()
                    if ex.normal(full, ref) >= 0.55:
                        left = True
                        break
                if not left:  # last try: turn round and walk the way we came
                    send("key", name="x", why="explore: let go (climbing?)")
                    time.sleep(1.0)
                    c2 = cal.crop(stream.latest())
                    back_way = (tried[0] + 180) % 360
                    send(
                        "hold",
                        keys=keys_for(back_way, ex.heading(c2)),
                        seconds=2.0,
                        why="explore: turn round, away from the rocks",
                    )
                    time.sleep(0.3)
                    full = stream.latest()
                    left = ex.normal(full, ref) >= 0.55
                    if left and target is not None:
                        given_up, target = (given_up + [target])[-12:], None
                if not left:
                    send("key", name="x", why="explore: let go (climbing?)")
                    recoveries.append(False)
                    why_stop = "could not leave the rocks in three tries (or swimming, a menu, a fight)"
                    break
                back = loc.locate(rg.look(cal.crop(full)))
                recoveries.append(back is not None)
                if back is None:
                    why_stop = "lost after leaving the rocks: the place could not be found again"
                    break
                cov.walk(pos, back)
                pos = back
                visited.append(pos.copy())
                if way is not None:
                    walls.add(climbed_at, way)
                    stuck[way] = stuck.get(way, 0) + 3
                climbs_to_target += 1
                climb_times.append(now)
                if target is not None and climbs_to_target >= 2:
                    given_up, target = (given_up + [target])[-12:], None
                way = keys = None
                walk.reset()
                continue
            # think again: on a timer, or at once when something forces it
            force = (
                way is None
                or seen["stuck"]
                or looping
                or (target is not None and away(target, pos) < 15)
            )
            if way is not None and ex.look_ahead(crop, way)[1] > 0.2:
                force = True  # water ahead on the way we walk
            if seen["wall"] and way is not None:
                walls.add(pos, way)
            if seen["stuck"] and way is not None:
                stuck[way] = stuck.get(way, 0) + 1.5
            if force or now - last_think >= RETHINK_S:
                last_think = now
                if (
                    target is not None
                    and now - target_since > 8
                    and away(target, pos) > target_dist - 4
                ):
                    given_up, target = (
                        (given_up + [target])[-12:],
                        None,
                    )  # no closer in 8 s: behind rock or water
                boxed_in = (
                    now - last_new > 60
                )  # nothing new for a minute: head far away (2026-12-27: stuck in a camp)
                if not route and (
                    target is None
                    or looping
                    or now - target_since > 40
                    or (boxed_in and now - target_since > 15)
                ):
                    target = ex.frontier(
                        crop, pos, history + visited, given_up, far_first=boxed_in
                    )
                    target_since, climbs_to_target = now, 0
                    target_dist = away(target, pos)
                elif now - target_since > 8 and int(now) % 8 == 0:
                    target_dist = away(target, pos)
                # boxed in (nothing new for a minute) or climbing again and again: leave along the own old trails, which are
                # known to be walkable, to a known place at the edge of the unknown; explore normally from there
                climbs_recent = [c for c in climb_times if now - c < 60]
                if (
                    not route
                    and (boxed_in or len(climbs_recent) >= 3)
                    and now - last_route_try > 30
                ):
                    last_route_try = now
                    route = memory.Trails(history + visited).route(
                        pos, memory.edge_score(cov)
                    )
                    routes += bool(route)
                if route:
                    while len(route) > 1 and np.hypot(*(route[0] - pos)) < 10:
                        route.pop(0)
                    if len(route) == 1 and np.hypot(*(route[0] - pos)) < 10:
                        route, last_new, target = (
                            [],
                            now,
                            None,
                        )  # arrived: explore from here
                    else:
                        target = route[min(2, len(route) - 1)]
                aim = (
                    None
                    if target is None
                    else math.degrees(
                        math.atan2(target[0] - pos[0], -(target[1] - pos[1]))
                    )
                    % 360
                )
                cam = ex.heading(crop)
                best = ex.choose(
                    crop,
                    pos,
                    cov,
                    cam,
                    way,
                    aim,
                    stuck,
                    walls,
                    boxed=now - last_new > 60,
                )
                if best is None:
                    send("drive", keys=[], seconds=0.1)
                    why_stop = "water close by on every way"
                    break
                if way is None or force or best[1] != way:
                    way = best[1]
                keys = keys_for(way, cam)
                if seen["stuck"]:
                    walk.reset()
            r = send(
                "drive", keys=keys, seconds=DRIVE_S, why=f"explore: walk {way} degrees"
            )
            if not r.get("ok"):
                why_stop = f"the helper refused: {r.get('error')}"
                break
            ms.append((time.perf_counter() - t0) * 1000)
            if now - last_log >= 1.0:
                last_log = now
                row = {"t": round(now, 1), "way": way, "keys": keys, "at": [round(float(pos[0]), 1), round(float(pos[1]), 1)],
                       "squares": len(cov.cells), "loop": looping, "health": hp, "walking_hud": round(ok, 2), "detect": seen["why"],
                       "target": None if target is None else [round(float(v), 1) for v in target]}  # fmt: skip
                with log.open("a") as f:
                    f.write(json.dumps(row) + "\n")
            time.sleep(max(0.0, LOOK_S - (time.perf_counter() - t0)))
    except Exception as e:  # noqa: BLE001 - whatever happens, the run's memory and summary are kept (2026-12-27)
        why_stop = f"error: {type(e).__name__}: {e}"
        import traceback

        (a.out / "error.txt").write_text(traceback.format_exc())
    send("drive", keys=[], seconds=0.1)
    if mem:
        mem.parent.mkdir(parents=True, exist_ok=True)
        loc.save(mem.with_suffix(".npz"))
        memory.save_state(mem.with_suffix(".json"), history + visited, walls.walls)
    s = memory.summary(
        visited, cov, (time.perf_counter() - t_start) / 60, recoveries, ms
    )
    s["new_squares_this_run"] = len(cov.cells) - start_cells
    s["new_squares_per_minute"] = round(
        s["new_squares_this_run"] / max(s["minutes"], 1e-6), 1
    )
    s["fights"] = len(fights)
    s["heals"] = heals
    s["prompts_seen"] = prompts
    s["taken"] = taken
    s["routes_out"] = routes
    s["fights_won"] = sum(1 for f in fights if f["outcome"] == "cleared")
    return {"stopped": why_stop, "memory": known, "looks": len(ms), **s}


def main(argv=None) -> int:
    from host import send

    import live_record

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--calibration", required=True)
    ap.add_argument("--seconds", type=float, default=180)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--memory")
    ap.add_argument(
        "--healer",
        type=int,
        help="team slot (1-4) of a healer; heals below half health",
    )
    ap.add_argument("--exe", default="GenshinImpact.exe")
    a = ap.parse_args(argv)
    cal = calibrate.Calibration.load(a.calibration)
    cal.confirmed = True
    a.out.mkdir(parents=True, exist_ok=True)
    stream = live_record.Stream(a.exe, cal)
    try:
        result = run(a, cal, send, stream)
    finally:
        send("drive", keys=[], seconds=0.1)
        stream.close(a.out / "recording", layout=cal.layout)
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
