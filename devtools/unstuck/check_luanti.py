"""Does "Get unstuck" work on real game pictures? Luanti, about two minutes (dev only).

    xvfb-run -a -s "-screen 0 1280x720x24" .venv/bin/python devtools/unstuck/check_luanti.py

Rule, written before the first run (2026-12-27): it notices at least 9 of 10 walls it is held against, and gives no false
alarm in three walks of 25 seconds over open grass. The pictures are what the app's AI gets (160 x 90, ten a second).
"""

import json
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from bot_mmorpg.plugins.explorer.luanti import MazeGame  # noqa: E402
from bot_mmorpg.plugins.explorer.maze import STEP, Maze  # noqa: E402
from bot_mmorpg.plugins.gameplay.game_window import small_picture  # noqa: E402
from bot_mmorpg.plugins.gameplay.unstuck import Unstuck  # noqa: E402

KEYS = {"W", "A", "S", "D", " "}


def hold(g, helper, seconds: float) -> tuple:
    """W held; when does the helper step in? (None = never), and how much the picture moved."""
    g.key_down("w")
    t0, at, moved = time.monotonic(), None, []
    while (t := time.monotonic()) - t0 < seconds:
        img = small_picture(g.shot())
        if helper.step(img, {"W"}, t) is not None:
            at = round(t - t0, 1)
            break
        if len(helper.past) > 1:
            a, b = helper.past[0][1], helper.past[-1][1]
            moved.append(float(abs(a - b).mean()))
        time.sleep(max(0, 0.1 - (time.monotonic() - t)))
    g.key_up("w")
    return at, round(sorted(moved)[len(moved) // 2], 2) if moved else None


def main():
    maze = Maze(int(sys.argv[1]) if len(sys.argv) > 1 else 100_201)
    g = MazeGame(maze)
    try:
        walks, walls = [], []
        for i, (x, z, yaw) in enumerate(((-6, 5, math.pi / 2), (5, -6, math.pi), (30, 12, -math.pi / 2))):  # fmt: skip
            g.ask("put", x=x, z=z, yaw=yaw)
            time.sleep(1.0)
            a = g.ask("where")
            r = hold(g, Unstuck(KEYS), 25)
            b = g.ask("where")
            walks.append([*r, round(math.dist((a["x"], a["z"]), (b["x"], b["z"])), 1)])
        for c in maze.cells():
            shut = [d for d, s in enumerate(STEP) if (c[0] + s[0], c[1] + s[1]) not in maze.open(c)]  # fmt: skip
            if shut and len(walls) < 10:
                g.put(c, shut[len(walls) % len(shut)])
                time.sleep(0.4)
                walls.append(hold(g, Unstuck(KEYS), 8))
    finally:
        g.close()
    noticed, false = sum(w[0] is not None for w in walls), sum(w[0] is not None for w in walks)  # fmt: skip
    print(json.dumps({"walks (alarm at s, movement, metres)": walks, "walls (noticed at s, movement)": walls}))  # fmt: skip
    print(json.dumps({"noticed": f"{noticed} of {len(walls)}", "false_alarms": false, "pass": noticed >= 9 and false == 0}))  # fmt: skip


if __name__ == "__main__":
    main()
