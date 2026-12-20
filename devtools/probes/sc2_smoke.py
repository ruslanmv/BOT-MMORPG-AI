import time
from sc2 import maps
from sc2.bot_ai import BotAI
from sc2.data import Difficulty, Race
from sc2.main import run_game
from sc2.player import Bot, Computer


class Idle(BotAI):
    async def on_step(self, iteration):
        if iteration == 0:
            for w in self.workers:
                w.gather(self.mineral_field.closest_to(w))
        if iteration > 2000:
            await self.client.leave()


t = time.time()
r = run_game(
    maps.get("AcropolisLE"),
    [Bot(Race.Protoss, Idle()), Computer(Race.Terran, Difficulty.Easy)],
    realtime=False,
    game_time_limit=300,
)
print("result", r, round(time.time() - t, 1), "s")
