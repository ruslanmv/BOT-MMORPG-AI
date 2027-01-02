"""All methods side by side on the same levels: one game each, from the start, no second try.

    python -m devtools.supertux_player.compare check NAME=MODEL.pt [NAME=MODEL.pt ...]
"""

import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import torch

from .learn import Player, Try, line, test
from .levels import levels


def simple(job):
    """Players without any learning."""
    kind, name = job
    rng = np.random.default_rng(3)
    t, over = Try([name], rng), False
    t.restart(name, 11)
    while not over and t.steps < 16 * 240:
        if kind == "random buttons":
            move = int(rng.integers(9)) if t.steps % 4 == 0 else move  # noqa: F821
        elif kind == "only run right":
            move = 2
        else:  # a simple rule: jump at walls, holes, spikes and enemies right ahead
            m = t.map[0]
            ahead = m[6:10, 8:11] & (1 | 4 | 16)
            hole = not (m[10:, 8:10] & 3).any()
            move = 4 if ahead.any() or hole or (not t.f["ground"] and t.f["vy"] < 0) else 2
            if t.f["ground"] and t.last == 4:
                move = 2  # let go of the button, or Tux does not jump again
        _, over = t.act(move)
    t.world.close()
    end = t.end or "time"
    way = 1.0 if end == "finish" else round(max(0.0, min(1 - t.best / max(1.0, t.start), 1.0)), 3)
    return dict(level=name, end=end, way=way, seconds=round(t.steps / 16, 1))


if __name__ == "__main__":
    if sys.argv[1] not in ("practice", "check"):
        raise SystemExit("final and Halloween levels are only for the one final test")
    with ProcessPoolExecutor(4) as pool:
        for kind in ("random buttons", "only run right", "simple jump rule"):
            print(f"{kind:28s}", line(list(pool.map(simple, [(kind, n) for n in levels(sys.argv[1])]))), flush=True)
        torch.manual_seed(0)
        print(f"{'untrained network':28s}", line(test(pool, Player().state_dict(), sys.argv[1])), flush=True)
        for pair in sys.argv[2:]:
            name, file = pair.split("=", 1)
            games = test(pool, torch.load(file, weights_only=True), sys.argv[1])
            print(f"{name:28s}", line(games), json.dumps([g["level"] for g in games if g["end"] == "finish"]), flush=True)
