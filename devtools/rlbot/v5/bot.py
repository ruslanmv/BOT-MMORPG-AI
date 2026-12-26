"""BOT-MMORPG-AI striker for Rocket League through RLBot v5 (offline matches vs Psyonix bots only).

Started by RLBot from bot.toml (run_command). The decisions are in striker_logic.py (tested without the game).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from rlbot import flat  # noqa: E402
from rlbot.managers import Bot  # noqa: E402

from striker_logic import decide  # noqa: E402


class BotmmoStriker(Bot):
    def get_output(self, packet: flat.GamePacket) -> flat.ControllerState:
        if len(packet.players) <= self.index or not packet.balls:
            return flat.ControllerState()
        car = packet.players[self.index]
        loc, ball = car.physics.location, packet.balls[0].physics.location
        d = decide(
            (loc.x, loc.y),
            car.physics.rotation.yaw,
            (ball.x, ball.y),
            self.team,
            car.boost,
        )
        return flat.ControllerState(
            throttle=d["throttle"],
            steer=d["steer"],
            handbrake=d["handbrake"],
            boost=d["boost"],
        )


if __name__ == "__main__":
    BotmmoStriker("botmmo/striker").run()
