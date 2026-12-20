"""BOT-MMORPG-AI striker for Rocket League through RLBot (offline / private matches only).

Plan (rule-based starter, to be tuned in design matches on the owner's PC):
- line up behind the ball relative to the enemy goal, then drive through it
- boost when far from the ball and roughly facing it
- if the ball is behind us and near our goal, go back to defend first
Uses only RLBot's official game-state packet and controller output: no memory reading.
Untested until the first run on the PC (2026-12-20). RLBot v4 Python API (BaseAgent).
"""

import math

from rlbot.agents.base_agent import BaseAgent, SimpleControllerState
from rlbot.utils.structures.game_data_struct import GameTickPacket


def angle_to(car, x, y):
    yaw = car.physics.rotation.yaw
    target = math.atan2(y - car.physics.location.y, x - car.physics.location.x)
    a = target - yaw
    while a > math.pi:
        a -= 2 * math.pi
    while a < -math.pi:
        a += 2 * math.pi
    return a


class BotmmoStriker(BaseAgent):
    def get_output(self, packet: GameTickPacket) -> SimpleControllerState:
        car = packet.game_cars[self.index]
        ball = packet.game_ball.physics.location
        me = car.physics.location
        # enemy goal: +y for blue (team 0), -y for orange (team 1)
        side = 1 if self.team == 0 else -1
        goal_y = 5120 * side
        # target: a point behind the ball on the line from enemy goal through the ball
        dx, dy = ball.x - 0, ball.y - goal_y
        n = math.hypot(dx, dy) or 1.0
        tx, ty = ball.x + dx / n * 350, ball.y + dy / n * 350
        ball_behind_us = (ball.y - me.y) * side < -300
        if ball_behind_us and abs(ball.y + 5120 * side) < 3000:
            tx, ty = 0, -4800 * side  # defend: go back to our goal first
        elif math.hypot(me.x - tx, me.y - ty) < 400:
            tx, ty = ball.x, ball.y  # lined up: drive through the ball
        a = angle_to(car, tx, ty)
        c = SimpleControllerState()
        c.steer = max(-1.0, min(1.0, a * 2.5))
        c.throttle = 1.0
        c.handbrake = abs(a) > 2.2
        dist = math.hypot(me.x - ball.x, me.y - ball.y)
        c.boost = abs(a) < 0.3 and dist > 1200 and car.boost > 0
        return c
