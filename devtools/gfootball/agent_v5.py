"""BOT-MMORPG-AI football controller for Google Research Football (no learning, rule-based).

Controls our active player from the raw observation:
- with the ball: shoot when close and central, otherwise run at goal; pass forward to the most
  open teammate when an opponent blocks the way
- without the ball: sprint to where the ball is going; slide only when an opponent has the
  ball right next to us and we're not in our own box
Coordinates: x from -1 (our goal) to 1 (their goal), y from -0.42 (top) to 0.42 (bottom).
"""

from __future__ import annotations

import math

IDLE, LEFT, TOP_LEFT, TOP, TOP_RIGHT, RIGHT, BOTTOM_RIGHT, BOTTOM, BOTTOM_LEFT = range(
    9
)
(
    LONG_PASS,
    HIGH_PASS,
    SHORT_PASS,
    SHOT,
    SPRINT,
    RELEASE_DIRECTION,
    RELEASE_SPRINT,
    SLIDING,
    DRIBBLE,
) = range(9, 18)
DIRS = [
    RIGHT,
    BOTTOM_RIGHT,
    BOTTOM,
    BOTTOM_LEFT,
    LEFT,
    TOP_LEFT,
    TOP,
    TOP_RIGHT,
]  # 0, 45, ... degrees (y down)


def direction(dx: float, dy: float) -> int:
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return IDLE
    a = math.degrees(math.atan2(dy, dx)) % 360
    return DIRS[int((a + 22.5) // 45) % 8]


def dist(a, b) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def act(obs: dict) -> int:
    me_i = obs["active"]
    me = obs["left_team"][me_i]
    ball = obs["ball"]
    ball_dir = obs["ball_direction"]
    opps = obs["right_team"]
    sticky = obs["sticky_actions"]  # 10: 8 directions, sprint, dribble
    have_ball = obs["ball_owned_team"] == 0 and obs["ball_owned_player"] == me_i

    if have_ball:
        goal = (1.0, 0.0)
        d_goal = dist(me, goal)
        if d_goal < 0.30 or (me[0] > 0.72 and abs(me[1]) < 0.25):
            return SHOT
        # own half and pressed: high ball to the most advanced teammate (v5)
        if me[0] < 0 and min(dist(me, o) for o in opps) < 0.06:
            return HIGH_PASS
        # opponent right in front of us (towards goal) -> pass to the most open forward teammate
        ahead = [
            o for o in opps if 0 < o[0] - me[0] < 0.12 and abs(o[1] - me[1]) < 0.06
        ]
        if ahead:
            best, best_score = None, -9.0
            for j, t in enumerate(obs["left_team"]):
                if j == me_i or t[0] < me[0] - 0.05:
                    continue
                free = min(dist(t, o) for o in opps)
                score = t[0] + 2 * free
                if free > 0.08 and score > best_score:
                    best, best_score = t, score
            if best is not None:
                return SHORT_PASS if dist(best, me) < 0.35 else LONG_PASS
        if not sticky[8]:
            return SPRINT
        # run at goal, drift towards the middle
        return direction(goal[0] - me[0], (goal[1] - me[1]) * 0.6)

    # without the ball: go where the ball will be
    target = (ball[0] + ball_dir[0] * 5, ball[1] + ball_dir[1] * 5)
    if obs["ball_owned_team"] == 1 and dist(me, ball) < 0.03 and me[0] > -0.7:
        return SLIDING
    if dist(me, target) > 0.05 and not sticky[8]:
        return SPRINT
    return direction(target[0] - me[0], target[1] - me[1])
