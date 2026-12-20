import sys

sys.path.insert(0, "/home/user/BOT-MMORPG-AI/devtools/sc2")
from sc2 import maps
from sc2.data import Difficulty, Race
from sc2.main import run_game
from sc2.player import Bot, Computer
import bots

r = run_game(
    maps.get("ThunderbirdLE"),
    [Bot(Race.Protoss, bots.SkyFleet()), Computer(Race.Zerg, Difficulty.Hard)],
    realtime=False,
    game_time_limit=1800,
    random_seed=7,
    save_replay_as=sys.argv[1],
)
print("result", r)
