"""CPU development teacher. Uses privileged map and PSim state on Warm Up only."""

import json
import math
import subprocess
import time

from .fetch import ROOT, require_dev, target, verify_runtime, digest
from .smoke import RADIUS, course

HZ = 10
LIMIT = 150 * HZ
TARGET = 85
PENALTY = 2.5


def clamp(value, lower, upper):
    return min(upper, max(lower, value))


def features(route, index, state):
    """Road angle, yaw rate and normalized speed. No teacher actions."""
    if len(state) != 10 or not all(map(math.isfinite, state)):
        raise ValueError("Expected ten finite native state values")
    if not 0 <= index < len(route):
        raise ValueError("Invalid route index")
    x, y, _, dx, dy, vx, vy, yaw, _, _ = state
    # Stay on this section of road even at a tight hairpin.
    index = min(
        range(index, min(len(route), index + 10)),
        key=lambda j: math.dist((x, y), route[j]),
    )
    aim = index
    while aim < len(route) - 1 and math.dist((x, y), route[aim]) < 15.0:
        aim += 1
    tx, ty = route[aim][0] - x, route[aim][1] - y
    angle = math.atan2(dy * tx - dx * ty, dx * tx + dy * ty)
    return index, (angle, yaw, (math.hypot(vx, vy) - 14.0) / 3.0)


def controls(observation, steer=True):
    """Aim 15 m ahead along the road, damp yaw, and hold about 14 m/s."""
    angle, yaw, speed = observation
    turn = clamp(0.64 * angle - 0.15 * yaw, -1, 1) if steer else 0
    error = -3.0 * speed
    gas = clamp(0.24 + 0.45 * error, 0, 1)
    brake = clamp(-0.4 * error - 0.32, 0, 1)
    return turn, gas, brake


def action(route, index, state, steer=True):
    index, observation = features(route, index, state)
    return index, controls(observation, steer)


def drive(route, goals, steer=True, *, policy=None, frames=None):
    """One fresh PSim per drive. Limit of 150 s in simulation time."""
    require_dev()
    verify_runtime()
    if digest(target("drive").read_bytes()) != target("drive.sha256").read_text():
        raise ValueError("The local PSim executable has changed")
    index = 0
    checkpoints = []
    off = 0
    peak = 0.0
    with subprocess.Popen(
        [str(target("drive"))],
        cwd=ROOT,
        stdout=subprocess.PIPE,
        stdin=subprocess.PIPE,
        text=True,
    ) as proc:
        for i in range(LIMIT + 1):
            values = tuple(map(float, proc.stdout.readline().split()))
            if len(values) != 10 or not all(map(math.isfinite, values)):
                raise RuntimeError(f"Bad native state {values!r}")
            x, y, _, _, _, vx, vy, _, onroad, reset = values
            peak = max(peak, math.hypot(vx, vy))
            if i and not onroad:
                off += 1
            if not reset and math.dist((x, y), goals[len(checkpoints)]) < RADIUS:
                checkpoints.append(i / HZ)
            if reset or len(checkpoints) == len(goals) or i >= LIMIT:
                if frames is not None:
                    frames.append([*values, 0, 0, 0, len(checkpoints)])
                break
            index, observation = features(route, index, values)
            turn, gas, brake = (
                controls(observation, steer)
                if policy is None
                else policy(i, observation)
            )
            if frames is not None:
                frames.append([*values, turn, gas, brake, len(checkpoints)])
            proc.stdin.write(f"{turn} {gas} {brake}\n")
            proc.stdin.flush()
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError("PSim exited with an error")
    return dict(
        times=checkpoints,
        reset=bool(reset),
        seconds=i / HZ,
        offroad_s=off / HZ,
        peak_mps=round(peak, 3),
        adjusted_s=round((i + off * PENALTY) / HZ, 2),
    )


def compare():
    straight, route, goals, first, _, _, _ = course()
    if first != 1 or len(goals) != 4 or straight[0] != (444, -300):
        raise ValueError("Only the original Warm Up development course is supported")
    start = time.perf_counter()
    teacher = drive(route, goals)
    repeat = drive(route, goals)
    mean_ms = round((time.perf_counter() - start) * 500, 2)
    baseline = drive(route, goals, steer=False)
    ok = (
        teacher == repeat
        and not teacher["reset"]
        and len(teacher["times"]) == len(goals)
        and teacher["adjusted_s"] <= TARGET
        and len(teacher["times"]) > len(baseline["times"])
    )
    return dict(
        teacher=teacher,
        no_steer=baseline,
        identical_repeat=teacher == repeat,
        avg_teacher_wall_ms=mean_ms,
        ok=ok,
    )


if __name__ == "__main__":
    result = compare()
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["ok"] else 1)
