"""BOT-MMORPG-AI striker decisions (plain Python, no RLBot import, so it runs and is tested anywhere).

Same rule as devtools/rlbot/botmmo_striker.py (RLBot v4): line up behind the ball relative to the enemy goal, drive
through it, defend first when the ball is behind us near our goal, boost only when far and facing the ball.
Offline / private matches against Psyonix bots only. Only the official game-state packet is read; no memory reading.
"""

from __future__ import annotations

import math


def angle_to(x: float, y: float, yaw: float, tx: float, ty: float) -> float:
    a = math.atan2(ty - y, tx - x) - yaw
    while a > math.pi:
        a -= 2 * math.pi
    while a < -math.pi:
        a += 2 * math.pi
    return a


def decide(me: tuple, yaw: float, ball: tuple, team: int, boost: float) -> dict:
    """me, ball = (x, y) in Unreal units; team 0 = blue (attacks +y). Returns the controller values."""
    side = 1 if team == 0 else -1
    goal_y = 5120 * side
    dx, dy = ball[0] - 0, ball[1] - goal_y
    n = math.hypot(dx, dy) or 1.0
    tx, ty = ball[0] + dx / n * 350, ball[1] + dy / n * 350
    ball_behind_us = (ball[1] - me[1]) * side < -300
    if ball_behind_us and abs(ball[1] + 5120 * side) < 3000:
        tx, ty = 0.0, -4800.0 * side  # defend: go back to our goal first
    elif math.hypot(me[0] - tx, me[1] - ty) < 400:
        tx, ty = ball[0], ball[1]  # lined up: drive through the ball
    a = angle_to(me[0], me[1], yaw, tx, ty)
    dist = math.hypot(me[0] - ball[0], me[1] - ball[1])
    return {
        "steer": max(-1.0, min(1.0, a * 2.5)),
        "throttle": 1.0,
        "handbrake": abs(a) > 2.2,
        "boost": abs(a) < 0.3 and dist > 1200 and boost > 0,
        "target": (tx, ty),
    }
