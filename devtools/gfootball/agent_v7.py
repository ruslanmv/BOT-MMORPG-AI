"""Football controller v7 = v6 + it knows that a dribbled ball is still ours (rule-based, numbers tuned on practice seeds).

The game says "nobody owns the ball" between two touches of a dribble (about half of all steps). v6 then stopped its run
and chased the ball; v7 keeps running where it wanted to go.

What v6 brought compared with v1 (agent.py):
- with the ball it compares 8 running directions: how much closer to a shot, and which opponents could get there first
- it compares every pass the same way: is the line free, is the teammate free, is he offside, is he further forward
- without the ball it runs to the first point where it can really meet the ball
- it handles kick-off, goal kick, free kick, corner, throw-in and penalty
All numbers are in P. The tuner (tune.py) changes them on practice seeds only; ``params_v7.json`` holds the result.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from agent import (
    BOTTOM,
    DIRS,
    DRIBBLE,
    HIGH_PASS,
    IDLE,
    LONG_PASS,
    RIGHT,
    SHORT_PASS,
    SHOT,
    SLIDING,
    SPRINT,
    TOP,
    direction,
    dist,
)

P = {
    "shot_d": 0.27,  # shoot when this close to the goal
    "shot_y": 0.20,  # and not further out than this
    "run_speed": 0.0085,  # our speed with the ball, per step
    "opp_speed": 0.0085,
    "reach": 0.025,  # an opponent this near can take the ball
    "danger": 3.0,  # how much a blocked direction costs
    "goal_y": 0.35,  # how strongly we drift to the middle
    "pass_bias": -0.10,  # below 0: prefer running
    "pass_free": 1.0,
    "pass_lane": 2.0,
    "pass_forward": 0.6,
    "pressed": 0.06,  # an opponent this near counts as pressure
    "keep": 0.05,  # bonus for keeping the same direction
    "chase_speed": 0.0100,  # our speed without the ball
    "lead": 6.0,  # steps we run ahead of an opponent with the ball
    "goal_side": 0.0,  # how far towards our goal we meet him
    "slide_d": 0.0,  # slide when this near (0 = never)
    "touch": 0.035,  # a free ball this near after our own touch is still ours
    "clear_x": -0.75,  # pressed behind this line: long high ball
}
_F = Path(__file__).with_name("params_v7.json")
if _F.exists():
    P.update(json.loads(_F.read_text()))

UNIT = {
    d: (math.cos(math.radians(45 * i)), math.sin(math.radians(45 * i)))
    for i, d in enumerate(DIRS)
}
_mem = {"steps_left": 0, "since": 99, "who": -1}


def _seg_dist(a, b, o):
    """Distance from o to the line a-b, and how far along (0..1)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy or 1e-9
    t = max(0.0, min(1.0, ((o[0] - a[0]) * dx + (o[1] - a[1]) * dy) / n))
    return math.hypot(a[0] + t * dx - o[0], a[1] + t * dy - o[1]), t


def _place_value(x, y):
    """How good is it to have the ball here: nearer to a shot is better."""
    return -math.hypot(1.0 - x, y * (1 + P["goal_y"] * (x > 0.4)))


def _run(me, opps, opp_dirs, facing):
    best, best_s, best_danger = RIGHT, -99.0, 0.0
    for d, (ux, uy) in UNIT.items():
        danger = 0.0
        for t in (4, 9, 15, 22):
            x, y = me[0] + ux * P["run_speed"] * t, me[1] + uy * P["run_speed"] * t
            if abs(y) > 0.41 or x > 0.99:
                danger = max(danger, 1.5 if t < 16 else 0.4)
                continue
            for o, v in zip(opps, opp_dirs):
                ox, oy = o[0] + v[0] * min(t, 5), o[1] + v[1] * min(t, 5)
                gap = math.hypot(x - ox, y - oy) - P["opp_speed"] * 0.7 * t - P["reach"]
                if gap < 0:
                    danger = max(danger, min(1.0, -gap / 0.05) * (1.0 - t / 40))
        x, y = me[0] + ux * P["run_speed"] * 22, me[1] + uy * P["run_speed"] * 22
        s = (_place_value(x, y) - _place_value(*me[:2])) / (P["run_speed"] * 22) - P[
            "danger"
        ] * danger
        s += P["keep"] * 4 * (ux * facing[0] + uy * facing[1])
        if s > best_s:
            best, best_s, best_danger = d, s, danger
    return best, best_s, best_danger


def _best_pass(obs, me_i, me):
    opps = obs["right_team"]
    line = max(
        sorted((o[0] for o in opps), reverse=True)[1], obs["ball"][0], 0.0
    )  # offside line
    best = (-99.0, None, None)
    for j, t in enumerate(obs["left_team"]):
        if j == me_i or j == 0 or t[0] > line - 0.005 or not obs["left_team_active"][j]:
            continue
        v = obs["left_team_direction"][j]
        d = dist(me, t)
        if d < 0.06 or d > 0.6:
            continue
        aim = (t[0] + v[0] * 8, t[1] + v[1] * 8)
        free = min(dist(aim, o) for o in opps)
        lane = min(
            (_seg_dist(me, aim, o)[0] / (0.4 + _seg_dist(me, aim, o)[1]) for o in opps),
            default=1,
        )
        s = (
            P["pass_free"] * min(free, 0.15) * 4
            + P["pass_lane"] * min(lane, 0.06) * 8
            - 1.2
        )
        s += P["pass_forward"] * (_place_value(*aim) - _place_value(*me[:2])) * 3
        kind = SHORT_PASS if d < 0.30 else LONG_PASS
        if lane < 0.02:
            kind, s = HIGH_PASS, s + (0.3 if d > 0.3 else -1)
        if s > best[0]:
            best = (s, aim, kind)
    return best


def _set_piece(obs, me_i, me):
    mode = obs["game_mode"]
    if mode == 6 or (mode == 3 and dist(me, (1, 0)) < 0.35):  # penalty, near free kick
        return SHOT
    if mode == 4:  # corner: high ball in front of goal
        return _aim_then(obs, BOTTOM if me[1] < 0 else TOP, HIGH_PASS)
    if mode == 2:  # goal kick
        return _aim_then(obs, RIGHT, HIGH_PASS)
    s, aim, kind = _best_pass(obs, me_i, me)
    if aim is None:
        return _aim_then(obs, RIGHT, HIGH_PASS if mode != 5 else SHORT_PASS)
    return _aim_then(obs, direction(aim[0] - me[0], aim[1] - me[1]), kind)


def _aim_then(obs, way, action):
    """Passes go where the stick points: point first, then kick."""
    return action if obs["sticky_actions"][way - 1] else way


def act(obs: dict) -> int:
    me_i = obs["active"]
    me = obs["left_team"][me_i]
    ball, bdir = obs["ball"], obs["ball_direction"]
    opps, sticky = obs["right_team"], obs["sticky_actions"]
    mine = obs["ball_owned_team"] == 0 and obs["ball_owned_player"] == me_i
    if obs["steps_left"] > _mem["steps_left"]:  # a new match
        _mem.update(since=99, who=-1)
    _mem["steps_left"] = obs["steps_left"]
    if obs["ball_owned_team"] != -1:
        _mem.update(
            since=0, who=obs["ball_owned_player"] if obs["ball_owned_team"] == 0 else -1
        )
    else:
        _mem["since"] += 1
    dribbling = (
        not mine
        and obs["ball_owned_team"] == -1
        and _mem["who"] == me_i
        and _mem["since"] < 25
        and ball[2] < 0.5
        and dist(me, ball) < P["touch"]
        and min(dist(o, ball) for o in opps) > dist(me, ball)
    )
    if obs["game_mode"] != 0 and (obs["ball_owned_team"] == 0 or dist(me, ball) < 0.03):
        return _set_piece(obs, me_i, me)
    if mine or dribbling:
        near = min(dist(me, o) for o in opps)
        if me_i == 0:  # keeper: kick it far
            return _aim_then(obs, RIGHT, HIGH_PASS)
        if (dist(me, (1, 0)) < P["shot_d"] and abs(me[1]) < P["shot_y"]) or (
            me[0] > 0.93 and abs(me[1]) < 0.12
        ):
            return SHOT
        facing = obs["left_team_direction"][me_i]
        n = math.hypot(*facing) or 1.0
        way, run_s, danger = _run(
            me, opps, obs["right_team_direction"], (facing[0] / n, facing[1] / n)
        )
        if near < P["pressed"] or danger > 0.5:
            s, aim, kind = _best_pass(obs, me_i, me)
            if aim is not None and s > run_s / 4 - P["pass_bias"]:
                return _aim_then(obs, direction(aim[0] - me[0], aim[1] - me[1]), kind)
            if me[0] < P["clear_x"] and near < P["pressed"]:
                return _aim_then(obs, RIGHT, HIGH_PASS)
        if sticky[9]:
            return DRIBBLE + 1  # let go of the slow dribble
        if not sticky[way - 1]:
            return way
        return SPRINT if not sticky[8] else way
    # without the ball: first point where we can meet it
    theirs = obs["ball_owned_team"] == 1
    if theirs:
        lead = P["lead"]
        target = (ball[0] + bdir[0] * lead - P["goal_side"], ball[1] + bdir[1] * lead)
        if dist(me, ball) < P["slide_d"] and me[0] > -0.7:
            return SLIDING
    else:
        target = (ball[0], ball[1])
        x, y, vx, vy, z, vz = ball[0], ball[1], bdir[0], bdir[1], ball[2], bdir[2]
        for t in range(1, 60):
            x, y, vx, vy = x + vx, y + vy, vx * 0.985, vy * 0.985
            z, vz = max(0.0, z + vz), vz - 0.0098 * 10 * 0.1
            target = (x, y)
            if z < 1.6 and dist(me, target) < P["chase_speed"] * t:
                break
    way = direction(target[0] - me[0], target[1] - me[1])
    if way == IDLE:
        return IDLE
    if not sticky[way - 1]:
        return way
    if not sticky[8]:
        return SPRINT
    return way
