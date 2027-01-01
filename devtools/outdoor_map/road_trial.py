"""Attended line mode for the Genshin bot. No recording. See ROUTE_A_LIVE.md."""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import cv2
import numpy as np

import check_camera
import drive_explore as drive
from temple_route import TempleMap
import trail_navigator as nav
from travel_camera import FollowCamera, Framing

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "devtools" / "learning_lab"))
from restore_team import verified_team  # noqa: E402

DATA = ROOT / ".dev-data"
SESSIONS = DATA / "game_sessions"
AREA = SESSIONS / "memory" / "main-area1"


def load_line(world, mini):
    plan = json.loads(
        (DATA / "trail-navigator" / "guidance.json").read_text(encoding="utf-8")
    )
    if plan.get("state") != "preview":
        raise ValueError("no preview")
    navigator = nav.Navigator(world, mini, AREA)
    path = [tuple(p) for p in plan["routes"][0]["points"]]
    if (
        len(path) < 2
        or len(set(path)) != len(path)
        or math.dist(plan["player"], navigator.origin) > 2
        or any(b not in navigator.graph.get(a, {}) for a, b in zip(path, path[1:]))
    ):
        raise ValueError("route and area memory disagree")
    return navigator, path


def walkable(obs, changed):
    return (
        obs.fresh
        and changed == obs.t
        and obs.on_foot
        and obs.screen.can_switch
        and obs.screen.active
        and not obs.screen.climbing
        and not obs.refused
        and obs.health is not None
        and obs.health >= 0.6
        and not obs.boxes
        and not obs.arrows
    )


class Shuttle:
    """Stay on this line. Never substitute a shortcut to the destination."""

    def __init__(self, path, pos, stops=(), staging=False):
        self.staging = staging
        self.stops = stops
        self.visits = []
        if stops and (
            math.dist(path[0], pos) > 4
            or stops[0] != 0
            or stops[-1] != len(path) - 1
            or sorted(set(stops)) != list(stops)
        ):
            raise ValueError("one-way route must start at A with ordered checkpoints")
        self.line = path
        self.forward = bool(stops) or math.dist(path[0], pos) <= math.dist(
            path[-1], pos
        )
        if min(math.dist(path[j], pos) for j in (0, -1)) > 5:
            raise ValueError("start away from route endpoints")
        self.legs = []
        self.partial = []
        self.interrupted = False
        self.distances = []
        self.stalls = 0
        self.slowest = 0.0
        self._reset(0.0)

    def _reset(self, t):
        self.path = self.line if self.forward else self.line[::-1]
        self.index = self.best = 0
        self.since = t
        self.stationary = False

    @classmethod
    def camera_check(cls, path, pos):
        """A short northbound check can start mid-route but earns no leg."""
        i = min(range(len(path)), key=lambda j: math.dist(pos, path[j]))
        if math.dist(pos, path[i]) > 4:
            raise ValueError("outside camera check corridor")
        s = cls(path, path[0])
        s.interrupted = True
        s.index = i
        s.pause(0)
        return s

    def pause(self, t):
        self.since = t
        self.best = self.index
        self.stationary = False

    def rejoin(self, t, pos):
        """Return toward the safe end after danger. Never score a skipped section."""
        if self.stops:
            if (
                min(math.dist(pos, p) for p in self.path[self.index : self.index + 12])
                > 5
            ):
                raise ValueError("outside one-way route after combat")
            self.pause(t)
            return
        if min(math.dist(pos, p) for p in self.line) > 5:
            raise ValueError("outside route after combat")
        # Do not immediately walk back toward the same enemy.
        self.interrupted = True
        self.forward = not self.forward
        self._reset(t)
        self.index = min(
            range(len(self.path)), key=lambda i: math.dist(pos, self.path[i])
        )
        self.pause(t)

    def approaching(self, pos, contact):
        """Only reverse on the inbound side of a recorded encounter."""
        if contact is None or math.dist(pos, contact) > 11:
            return False
        upcoming = self.path[self.index : self.index + 18]
        return (
            min(math.dist(q, contact) for q in upcoming) < math.dist(pos, contact) - 2
        )

    def guide(self, t, pos):
        path = self.path
        d = min(math.dist(pos, p) for p in path)
        self.distances.append(d)
        i = min(
            range(self.index, min(len(path), self.index + 15)),
            key=lambda j: math.dist(pos, path[j]),
        )
        if math.dist(pos, path[i]) > 7:
            return dict(state="hold", reason="off the selected line")
        self.index = i
        elapsed = t - self.since
        self.slowest = max(self.slowest, elapsed)
        if elapsed >= 10 and not self.stationary:
            self.stalls += 1
            self.stationary = True
        if self.index >= self.best + 2:
            self.pause(t)
        if elapsed >= 15:
            return dict(state="hold", reason="no forward progress")
        if self.stops:
            stop = self.stops[len(self.visits)]
            gap = math.dist(pos, path[stop])
            radius = 2 if self.staging and self.visits else 4
            if abs(i - stop) <= 5 and gap <= radius:
                self.visits.append(
                    dict(
                        point=("approach", "A")[len(self.visits)]
                        if self.staging
                        else chr(65 + len(self.visits)),
                        t=round(t, 1),
                        gap=round(gap, 2),
                    )
                )
                if len(self.visits) == len(self.stops):
                    return dict(state="arrived")
            elif i > stop + 4:
                return dict(state="hold", reason="missed checkpoint")
        if self.index >= len(path) - 4 and math.dist(pos, path[-1]) <= (
            2 if self.staging else 3
        ):
            if self.stops:
                return dict(state="hold", reason="missed checkpoint")
            (self.partial if self.interrupted else self.legs).append(
                dict(direction="forward" if self.forward else "reverse", t=round(t, 1))
            )
            self.interrupted = False
            self.forward = not self.forward
            self._reset(t)
            path = self.path
        segment = path[self.index :]
        cue = nav.ahead(pos, segment)
        if cue.get("target") == segment[0] and len(segment) > 1:
            # Rejoin obliquely. A perpendicular correction can point back
            # toward the lake even while the next bend leads away from it.
            lead = nav.ahead(segment[0], segment)
            if lead.get("target") is not None:
                goal = lead["target"]
                cue["target"] = goal
                cue["bearing"] = nav.bigmap.compass(goal[0] - pos[0], goal[1] - pos[1])
        return cue

    def report(self):
        ds = self.distances
        return dict(
            legs=self.legs,
            partial=self.partial,
            checkpoints=self.visits,
            walk_fixes=len(ds),
            within_5=sum(d <= 5 for d in ds),
            max_off=round(max(ds, default=0), 2),
            median_off=round(float(np.median(ds)), 2) if ds else None,
            stalls=self.stalls,
            longest_without_progress=round(self.slowest, 2),
        )


def locate(navigator, crop, prior=None):
    if isinstance(navigator, TempleMap):
        return navigator.fix(crop, prior)
    if prior is not None:
        try:
            pos, _ = nav.locate(navigator.keys, crop, prior)
        except ValueError:
            pos, _ = nav.locate(navigator.keys, crop)
        if math.dist(pos, prior) > 10:
            raise ValueError("position jumped")
        return pos
    return nav.locate(navigator.keys, crop)[0]


def steer_target(navigator, pos, path, cue):
    """Look past a one-cell zigzag only when the chord stays on the dry trail."""
    near = cue["target"]
    if math.dist(pos, near) >= 4 or len(path) < 3:
        return near
    for j in range(min(7, len(path) - 1), 1, -1):
        target = path[j]
        if not 4 <= math.dist(pos, target) <= 7:
            continue
        chord = np.linspace(pos, target, 12)
        if all(min(math.dist(q, p) for p in chord) <= 2 for q in path[: j + 1]):
            if navigator.clear_segment(pos, target):
                return target
    return near


def safe_drive(navigator, pos, crop, bearing, cam, line=(), yaw=0, front=False):
    """If the closest key points at water, consider only dry steps along the line."""

    mid = cam + yaw / 2

    def offset(axis):
        return abs((axis + mid - bearing + 180) % 360 - 180)

    preferred = drive.keys_for(bearing, mid)

    def dry(way, alternate):
        theta = math.radians(way)
        near = pos + np.array([math.sin(theta), -math.cos(theta)]) * 2
        if alternate:
            if (
                not line
                or abs((way - bearing + 180) % 360 - 180) > 80
                or min(math.dist(near, p) for p in line) > 5
            ):
                return False
            if math.dist(near, line[-1]) >= math.dist(pos, line[-1]):
                return False
        return (
            navigator.clear_segment(pos, near)
            and drive.ex.look_ahead(crop, way, 14, 32)[1] <= 0.2
        )

    angles = (cam, mid, cam + yaw) if yaw else (cam,)
    for axis in sorted(drive.ex.WAYS, key=offset):
        key = drive.ex.WAYS[axis]
        if front and "s" in key:
            continue
        if all(dry((axis + a) % 360, key != preferred) for a in angles):
            return key, axis
    return None


def apply_view(send, frame, keys, remaining):
    """A mouse-only command first releases held keys in the game helper."""
    if frame.stationary:
        result = send(
            "mouse",
            dx=frame.dx,
            dy=0,
            seconds=frame.duration,
            why="Route A: turn to face the next stretch",
        )
        return result.get("ok") and result.get("moved") == [frame.dx, 0]
    result = send(
        "drive",
        keys=keys,
        seconds=min(0.72, max(0.1, remaining)),
        turn=frame.dx,
        why="Route A: follow the saved line",
    )
    return result.get("ok") and result.get("turned", 0) == frame.dx


def run(
    navigator,
    path,
    cal,
    stream,
    send,
    write,
    *,
    stage=False,
    contact=None,
    follow_camera=True,
    camera_check=False,
    clock=time.perf_counter,
    sleep=time.sleep,
):
    if camera_check and (stage or not follow_camera or contact is None):
        raise ValueError("camera check requires forward view and a danger marker")
    first = stream.latest()

    def hp(f):
        return drive.ex.health(f, cal)

    screen = drive.survival_engine.tm.Reader().read(first)
    if not verified_team(screen, hp(first), 0.98) or screen.climbing:
        raise ValueError("party or walking screen not ready")
    start = locate(navigator, cal.crop(first))
    temple = isinstance(navigator, TempleMap)
    stops = ()
    if temple:
        if stage:
            if math.dist(start, path[0]) <= 4:
                raise ValueError("already at A")
            trail = json.loads(
                (DATA / "trail-navigator" / "guidance.json").read_text(encoding="utf-8")
            )["routes"][0]["points"]
            path = navigator.approach(start, trail)
            stops = [0, len(path) - 1]
        else:
            stops = navigator.stops
    elif stage:
        # Approach only from a linked, recorded path. No speculative walks.
        navigator.check_snap(start)
        tree, cost = nav.search(navigator.graph, nav.nearest(navigator.graph, start))
        end = min((path[0], path[-1]), key=lambda p: cost.get(p, math.inf))
        path = nav.trace(tree, end)
        if math.dist(start, end) <= 5:
            raise ValueError("already at the endpoint")
    shuttle = (
        Shuttle.camera_check(path, start)
        if camera_check
        else Shuttle(path, start, stops, staging=temple and stage)
    )
    camera = FollowCamera() if follow_camera else None
    hud = drive.ex.Hud(drive.ex.Hud.corner(first))
    if hud.refs[0].std() < 5:
        raise ValueError("unreadable walking HUD")
    view = drive.memory.View()
    compass = drive.memory.Compass()
    last = start

    def heading(frame):
        return (
            view.see(drive.ex.heading_scores(cal.crop(frame))) + compass.fix()
        ) % 360

    def where(frame):
        nonlocal last
        try:
            last = locate(navigator, cal.crop(frame), last)
            return last
        except ValueError:
            return None

    def free(frame):
        crop = cal.crop(frame)
        return [w for w in drive.ex.WAYS if drive.ex.look_ahead(crop, w)[1] <= 0.2]

    eyes = drive.survival_engine.Eyes(
        stream.latest,
        hp,
        hud.score,
        heading,
        where,
        free,
        seen=lambda frame: (view.raw + compass.fix()) % 360,
    )
    hands = drive.survival_engine.Hands(send, sleep, view.turned)
    started = clock()

    def elapsed():
        return clock() - started

    engine = drive.survival_engine.Engine(eyes, hands, elapsed)
    why = "time is up"
    limit = 45 if camera_check else 120 if stage else 300
    missed = climbs = pauses = 0
    unclear = anchor = None
    busy = False
    recovering = False
    previous_fix = None
    blocked_since = None
    last_turn = -math.inf
    samples = []
    enemy_frames = 0

    def release():
        return send("drive", keys=[], seconds=0.1).get("ok")

    def note(**row):
        item = dict(t=round(elapsed(), 2), **row)
        samples.append(item)
        write(item)

    note(
        event="start",
        route="Test 01" if temple else "Route A",
        combat=True,
        enemy_detection=True,
        pos=start.round(2).tolist(),
        stage=stage,
        follow_camera=follow_camera,
        camera_check=camera_check,
    )
    try:
        while elapsed() < limit:
            full = stream.latest()
            act = engine.tick(full)
            obs = engine.last_obs
            enemy_frames += int(bool(obs.boxes or obs.arrows))
            now = elapsed()
            if act.do == "takeover" or hands.refused:
                why = "handoff or helper refusal"
                break
            if act.do != "explore" or act.value == "resume":
                if not busy:
                    pauses += 1
                    note(event="survival")
                busy = True
                anchor = unclear = None
                continue
            if busy:
                view.forget()
                compass = drive.memory.Compass()
                camera = FollowCamera() if follow_camera else None
                shuttle.pause(now)
                recovering = True
                previous_fix = blocked_since = None
                busy = False
                note(event="resume")
            if obs.screen.climbing:
                climbs += 1
                why = "climb detected"
                break
            crop = cal.crop(full)
            try:
                if not walkable(obs, eyes.changed) or engine.mind.threatened(now):
                    raise ValueError("walking screen not clear")
                pos = locate(navigator, crop, last)
                if recovering:
                    prior = previous_fix
                    previous_fix = pos
                    if prior is None or math.dist(pos, prior) > 2:
                        raise ValueError("confirm post-combat position")
                    shuttle.rejoin(now, pos)
                    note(
                        event="rejoined",
                        pos=pos.round(2).tolist(),
                        forward=shuttle.forward,
                    )
                    recovering = False
            except ValueError as exc:
                missed += 1
                if not release():
                    why = "helper refusal"
                    break
                anchor = None
                if unclear is None:
                    unclear = now
                    note(event="hold", reason=str(exc))
                if now - unclear >= 5:
                    why = str(exc)
                    break
                sleep(0.12)
                continue
            unclear = None
            last = pos
            if not stage and shuttle.approaching(pos, contact):
                if now - last_turn < 10 or min(math.dist(pos, p) for p in path) > 5:
                    why = "cannot safely turn away from contact"
                    break
                shuttle.rejoin(now, pos)
                last_turn = now
                anchor = blocked_since = None
                note(event="avoid contact", pos=pos.round(2).tolist())
            cue = shuttle.guide(now, pos)
            if stops and cue["state"] == "arrived":
                why = "staged" if stage else "arrived"
                if not release():
                    why = "helper refusal"
                    break
                note(event=why, pos=pos.round(2).tolist(), checkpoints=shuttle.visits)
                break
            if stage and shuttle.legs:
                why = "staged"
                break
            if cue["state"] != "follow":
                why = cue.get("reason", "no guidance")
                break
            target = cue["target"]
            steering_line = navigator.lane if temple and not stage else shuttle.path
            if temple and not stage:
                # Checkpoints and distances always use the owner's original trace.
                target = steering_line[min(shuttle.index + 6, len(steering_line) - 1)]
                if math.dist(pos, target) > 9:
                    why = "too far from the road center"
                    break
                cue["target"] = target
            if not navigator.clear_segment(pos, target):
                why = "terrain blocks the turn"
                break
            if camera:
                target = steer_target(
                    navigator,
                    pos,
                    steering_line[shuttle.index : shuttle.index + 8],
                    cue,
                )
                cue["bearing"] = nav.bigmap.compass(*(np.asarray(target) - pos))
            try:
                scores = (
                    navigator.heading_scores(crop, pos)
                    if temple
                    else drive.ex.heading_scores(crop)
                )
            except ValueError as exc:
                why = str(exc)
                break
            raw = view.see(scores)
            if anchor and math.dist(anchor[0], pos) >= 2.5:
                origin, axis, observed = anchor
                went = nav.bigmap.compass(*(pos - origin))
                view.walked(axis, went)
                compass.add(axis, observed, went)
                raw = view.cam
                anchor = None
            measured = (raw + compass.fix()) % 360
            cam = camera.stabilize(measured) if camera else measured
            try:
                frame = (
                    camera.plan(
                        steering_line,
                        shuttle.index,
                        shuttle.forward,
                        cam,
                        view.raw,
                        now,
                    )
                    if camera
                    else Framing(cam)
                )
            except ValueError as exc:
                why = str(exc)
                break
            if not frame.stationary:
                args = (
                    navigator,
                    pos,
                    crop,
                    cue["bearing"],
                    cam,
                    shuttle.path[shuttle.index : shuttle.index + 9],
                )
                motion = safe_drive(*args, yaw=frame.yaw, front=follow_camera)
                if not motion and frame.dx:
                    # Preserve a safe straight step when the sweep would touch water.
                    frame = Framing(frame.aim)
                    motion = safe_drive(*args, front=True)
            if not frame.stationary and not motion:
                if not release():
                    why = "helper refusal"
                    break
                anchor = None
                if blocked_since is None:
                    blocked_since = now
                    note(event="no dry heading")
                if now - blocked_since >= 3:
                    if (
                        not stage
                        and not stops
                        and now - last_turn >= 10
                        and min(math.dist(pos, p) for p in path) <= 5
                    ):
                        shuttle.rejoin(now, pos)
                        last_turn = now
                        blocked_since = None
                        note(event="shore turn", pos=pos.round(2).tolist())
                        continue
                    why = "unsafe keyboard direction"
                    break
                sleep(0.12)
                continue
            blocked_since = None
            remain = limit - elapsed()
            if remain <= 0:
                break
            if elapsed() - obs.t > 0.85:
                if not release():
                    why = "helper refusal"
                    break
                anchor = None
                missed += 1
                continue
            if frame.dx and remain < max(0.4, frame.duration):
                if not release():
                    why = "helper refusal"
                    break
                sleep(min(0.12, remain))
                continue
            keys, axis = ("", None) if frame.stationary else motion
            if not apply_view(send, frame, keys, remain):
                why = "unconfirmed walking or camera command"
                break
            if frame.dx:
                anchor = None
                camera.sent(frame, view.raw, now)
                view.turned(frame.yaw)
            elif not anchor or anchor[1] != axis:
                anchor = (pos, axis, raw)
            sample = dict(
                t=round(now, 2),
                event="pan" if frame.stationary else "walk",
                pos=pos.round(2).tolist(),
                off=round(shuttle.distances[-1], 2),
                index=shuttle.index,
                forward=shuttle.forward,
                cam=round(measured),
                steering_cam=round(cam),
                observed=round(view.raw),
                aim=round(frame.aim, 1),
                yaw=round(frame.yaw, 2),
                key=keys,
                hp=obs.health,
                legs=len(shuttle.legs),
                visited=len(shuttle.visits),
            )
            samples.append(sample)
            write(sample)
            sleep(0.12)
    finally:
        release()
    duration = elapsed()
    finish = engine.finish(180)
    release()
    result = shuttle.report()
    safety = engine.says()
    result.update(
        seconds=round(duration, 2),
        stop=why,
        finish=finish,
        climbs=climbs,
        missed=missed,
        interruptions=pauses,
        lowest=safety["lowest_health"],
        threats=safety["threats"],
        enemy_frames=enemy_frames,
        strikes=safety["tracking"]["strikes"],
        wins=safety["won"],
        teleports=safety["teleports"],
        camera=check_camera.summary(samples),
        deaths=safety["team"]["fell"],
        takeovers=safety["takeovers"],
    )
    result["passed"] = not (stage or camera_check or temple) and passed(result)
    if temple and not stage:
        result["passed"] = temple_passed(result, len(stops))
    return result


def temple_passed(r, count):
    score = r["camera"]
    return (
        r["stop"] == "arrived"
        and len(r["checkpoints"]) == count
        and r["seconds"] <= 300
        and r["finish"] == "safe"
        and not any(
            r[k] for k in ("stalls", "climbs", "deaths", "takeovers", "teleports")
        )
        and r["within_5"] >= 0.9 * r["walk_fixes"]
        and score["samples"] >= 30
        and score["meets_angles"]
        and score["backward"] == 0
        and score["max_walking_yaw"] <= 15
    )


def passed(r):
    return (
        r["seconds"] >= 300
        and r["stop"] == "time is up"
        and r["finish"] == "safe"
        and not (r["stalls"] or r["climbs"] or r["takeovers"] or r["deaths"])
        and r["walk_fixes"] > 0
        and r["within_5"] >= 0.9 * r["walk_fixes"]
        and any(leg["direction"] == "forward" for leg in r["legs"])
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--world", required=True)
    parser.add_argument("--mini", required=True)
    parser.add_argument("--stage", action="store_true")
    parser.add_argument(
        "--temple",
        help="Original 881 x 491 Test 01 drawing with --world set to the clean map",
    )
    parser.add_argument(
        "--to", choices=list("BCDEFGH"), help="One-way destination from A, default B"
    )
    parser.add_argument(
        "--fixed-camera", action="store_true", help="Keyboard-only route following"
    )
    parser.add_argument(
        "--camera-check",
        action="store_true",
        help="Separate 45 s northbound framing check",
    )
    parser.add_argument(
        "--avoid-contact",
        type=float,
        nargs=2,
        metavar=("X", "Y"),
        help="Previously observed danger in the saved area frame",
    )
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    world, mini = cv2.imread(args.world), cv2.imread(args.mini)
    if args.temple:
        if args.camera_check or args.avoid_contact or args.fixed_camera:
            parser.error("Test 01 uses forward view and one-way checkpoints")
        navigator = TempleMap(
            world, mini, cv2.imread(args.temple), AREA, args.to or "B"
        )
        path = navigator.path
        print(
            "Test 01",
            len(path),
            navigator.stops,
            navigator.inliers,
            navigator.error,
            flush=True,
        )
    else:
        if args.to:
            parser.error("--to needs --temple")
        navigator, path = load_line(world, mini)
        print("Route A", len(path), path[0], path[-1], flush=True)
    if not args.live:
        return
    import host
    import live_record

    cal = drive.calibrate.Calibration.load(SESSIONS / "calibration.json")
    cal.need_confirmed()
    if cal.turning:
        raise ValueError("north up only")
    name = time.strftime("stage-%m%d%H%M%S" if args.stage else "trial-%m%d%H%M%S")
    dest = DATA / "trail-navigator" / name
    dest.mkdir()
    print(name, flush=True)
    stream = live_record.Stream("GenshinImpact.exe", cal, keep_every=100000)
    try:
        with (dest / "walk.jsonl").open("x") as out:
            result = run(
                navigator,
                path,
                cal,
                stream,
                host.send,
                lambda row: print(json.dumps(row), file=out, flush=True),
                stage=args.stage,
                contact=args.avoid_contact,
                follow_camera=not args.fixed_camera,
                camera_check=args.camera_check,
            )
        (dest / "result.json").write_text(json.dumps(result), encoding="utf-8")
        print(json.dumps(result), flush=True)
    finally:
        stream.close()


if __name__ == "__main__":
    main()
