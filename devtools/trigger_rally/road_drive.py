"""Drive any Trigger Rally road headless and score it by the game's own time limit."""

import math
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .fetch import ROOT
from .roads import RADIUS, ROADS, plan

HZ = int(os.environ.get("RALLY_HZ", 25))
PENALTY = 2.5


class Road:
    def __init__(self, key, info):
        self.key, self.info = key, info
        made = plan(key, info)
        self.route = np.array(made["route"])
        self.length = made["length_m"]
        self.limit = info["target_s"]
        # the ground under the line: its grip (tarmac 1.5, ice 0.2) and how much it slows the car
        self.hold, self.drag = np.array(made["hold"]), np.array(made["drag"])
        # curvature over a 12 m window: turning angle per metre
        r, k = self.route, 3
        a, b, c = r[: -2 * k], r[k:-k], r[2 * k :]
        u, v = b - a, c - b
        turn = np.arctan2(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0], (u * v).sum(1))
        self.bend = np.pad(turn / (2.0 * k), (k, k))
        # slope, and how sharply the road falls away (a crest lifts the car off the ground)
        z = np.convolve(np.pad(made["z"], 2, "edge"), np.ones(5) / 5, "valid")
        self.slope = np.gradient(z, 2.0)
        lift = np.gradient(self.slope, 2.0)
        self.crest, self.ramp = np.maximum(0.0, -lift), np.maximum(0.0, lift)


PAST = int(os.environ.get("RALLY_PAST", 15))  # route points behind a checkpoint: then it counts as missed


def gates_of(rd):
    """Where the line passes each checkpoint, in driving order."""
    gates, first = [], 0
    for goal in np.array(rd.info["goals"], float):
        away = np.hypot(*(rd.route[first:] - goal).T)
        near = int(np.argmax(away < 28)) if (away < 28).any() else int(away.argmin())
        end = near + int(np.argmax(np.r_[away[near:] >= 28, True]))
        first += near + int(away[near : max(end, near + 1)].argmin())
        gates.append((first, *goal))
    return gates


def back_out(road, index, s, action, state):
    """Stuck for 1.5 s: reverse for 1.6 s, wheels turned the other way. Same for every driver."""
    if state["back"] > 0:
        state["back"] -= 1
        return state["turn"], -1.0, 0.0
    slow = math.hypot(s[5], s[6]) < 1.2
    state["slow"] = state["slow"] + 1 if slow else 0
    if state["slow"] > 1.5 * HZ:
        aim = road.route[min(index + 6, len(road.route) - 1)]
        side = s[3] * (aim[1] - s[1]) - s[4] * (aim[0] - s[0])
        state.update(slow=-HZ, back=int(1.6 * HZ), turn=-0.8 if side > 0 else 0.8)
    return action


def drive(road, policy, *, car="fox_wrc", slack=1.0, frames=None, ahead=None):
    """One fresh run. Pass = every checkpoint in order, no reset, inside the game's time.

    `ahead`: notes for the look-ahead teacher; the state then ends with the teacher's move.
    """
    info, route, goals = road.info, road.route, road.info["goals"]
    args = [info["pixels"], info["tile"], info["hz"], info["vt"], *info["start"], info["degrees"]]
    args.append(f"../../cars/{car}.vehicle")
    args.append(250 // HZ)
    args += [ahead] if ahead else []
    stop = int(info["target_s"] * slack * HZ)
    index = got = off = moved = 0
    gates, back = gates_of(road), None
    broke = False
    helper = dict(slow=-2 * HZ, back=0, turn=0.0)
    peak = 0.0
    with subprocess.Popen(
        [str(ROOT / "drive-road"), *map(str, args)],
        cwd=ROADS / road.key,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as proc:
        for i in range(stop + 1):
            line = proc.stdout.readline().split()
            if len(line) not in ((18, 19) if ahead else (15,)) or not all(math.isfinite(float(v)) for v in line):
                if not i:
                    raise RuntimeError(f"{road.key}: the physics program did not start")
                broke = True  # counts as a failed run
                break
            s = tuple(map(float, line))
            off += bool(i and not s[8])
            peak = max(peak, math.hypot(s[5], s[6]))
            if not s[9] and math.dist(s[:2], goals[got]) < RADIUS:
                got += 1
            # the nearest route point a little ahead, never jumping to another stretch
            near = route[index : index + 25] - s[:2]
            step = int((near**2).sum(1).argmin())
            index += step
            moved = i if step else moved
            # a missed checkpoint: the route waits there, so the driver sees that it must go back
            if got == len(goals):
                back = None
            elif back != got and index > gates[got][0] + PAST:
                back, moved = got, i
            if back == got:
                index = min(index, gates[got][0])
            action = (0, 0, 0)
            done = s[9] or got == len(goals) or i >= stop or i - moved > 20 * HZ
            if not done:
                action = back_out(road, index, s, policy(road, index, s), helper)
            if frames is not None:
                frames.append([*s[:10], *action, index, got])
            if done:
                break
            proc.stdin.write("%.7g %.7g %.7g\n" % tuple(action))
            proc.stdin.flush()
        if not broke:
            proc.stdin.close()
        else:
            proc.kill()
    adjusted = (i + PENALTY * off) / HZ
    finished = got == len(goals) and not s[9] and not broke
    # one smooth number for practice: way done in time, plus the time left over
    way = index / (len(route) - 1)
    score = 1 + 2 * (road.limit - adjusted) / road.limit if finished else way
    score -= 0.5 * PENALTY * off / HZ / road.limit if not finished else 0
    return dict(
        road=road.key,
        score=round(max(score, -0.5), 4),
        passed=bool(finished and adjusted <= road.limit),
        finished=bool(finished),
        reset=bool(s[9]),
        broke=broke,
        checkpoints=f"{got}/{len(goals)}",
        done=round(way, 3),
        seconds=i / HZ,
        off_s=off / HZ,
        adjusted_s=round(adjusted, 1),
        limit_s=road.limit,
        peak=round(peak, 1),
    )


def drive_all(roads, policy, workers=4, **kw):
    """The physics runs in its own processes, so threads are enough."""
    with ThreadPoolExecutor(workers) as pool:
        return list(pool.map(lambda r: drive(r, policy, **kw), roads))


def line(rows):
    n = len(rows)
    return (
        f"passed {sum(r['passed'] for r in rows)}/{n}, finished "
        f"{sum(r['finished'] for r in rows)}, resets {sum(r['reset'] for r in rows)}, "
        f"mean way {sum(r['done'] for r in rows) / n:.2f}"
    )
