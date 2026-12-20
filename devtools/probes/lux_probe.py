import time
import numpy as np
from luxai_s3.wrappers import LuxAIS3GymEnv

t = time.time()
env = LuxAIS3GymEnv(numpy_output=True)
obs, info = env.reset(seed=1)
print("reset", round(time.time() - t, 1))
o = obs["player_0"]


def show(d, p=""):
    for k, v in d.items():
        if isinstance(v, dict):
            show(v, p + k + ".")
        else:
            print(p + k, getattr(v, "shape", v), getattr(v, "dtype", ""))


show(o)
print(info["params"])
t = time.time()
for s in range(505):
    a = {p: np.zeros((16, 3), dtype=np.int16) for p in ("player_0", "player_1")}
    obs, r, term, trunc, _ = env.step(a)
    if s in (0, 1, 99, 100, 101):
        print(
            s,
            obs["player_0"]["steps"],
            obs["player_0"]["match_steps"],
            obs["player_0"]["team_wins"],
            term,
            trunc,
        )
    if np.all(term["player_0"]) if isinstance(term, dict) else False:
        break
print(
    "505 steps",
    round(time.time() - t, 1),
    obs["player_0"]["team_wins"],
    obs["player_0"]["team_points"],
)
