"""Trivial "drive at the ball" bot: the Rocket League rule's difficulty yardstick (docs/rocket-league-task.md step 1).

Steers straight at the ball at full throttle, never boosts, never jumps. If even this wins half its matches against
the opponent, the opponent is too easy. Offline RLBot v5 matches only.
"""

from __future__ import annotations

import math

from rlbot import flat
from rlbot.managers import Bot


def chase(me: tuple, yaw: float, ball: tuple) -> float:
    """Steer value in [-1, 1] that turns the car towards the ball."""
    a = math.atan2(ball[1] - me[1], ball[0] - me[0]) - yaw
    while a > math.pi:
        a -= 2 * math.pi
    while a < -math.pi:
        a += 2 * math.pi
    return max(-1.0, min(1.0, 2.0 * a))


class BallChaser(Bot):
    def get_output(self, packet: flat.GamePacket) -> flat.ControllerState:
        if len(packet.players) <= self.index or not packet.balls:
            return flat.ControllerState()
        car = packet.players[self.index]
        loc, ball = car.physics.location, packet.balls[0].physics.location
        return flat.ControllerState(
            throttle=1.0,
            steer=chase((loc.x, loc.y), car.physics.rotation.yaw, (ball.x, ball.y)),
        )


if __name__ == "__main__":
    BallChaser("botmmo/ball_chaser").run()
