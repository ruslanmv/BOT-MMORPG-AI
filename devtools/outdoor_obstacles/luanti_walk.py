"""Walk around in Luanti's free land with real keys and let the walk label the pictures (RULE.md; dev only).

    python devtools/outdoor_obstacles/luanti_walk.py --seeds 61001-61040 --out .dev-data/outdoor-obstacles/luanti --display :81

The walker is simple on purpose: it goes anywhere, so that it also meets walls. The position plays the part of the minimap: 1 map pixel is
2 metres, a little shaky. Nothing else of the game is used for a label. Turning and changing place is done by the test mod, to save time.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tempfile
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "outdoor_map"), str(HERE.parent / "luanti_wood")]  # fmt: skip
import detect  # noqa: E402
from tries import Tries  # noqa: E402

PX = 2.0  # metres a map pixel
SHAKE = 0.25  # map pixels, about what the minimap matching has
LOOK_S = 0.35
DOWN = 0.3
KEYS = {"w": ("w",), "w+a": ("w", "a"), "w+d": ("w", "d")}
WET = """
function ops.wet(id, o)
  local p = me():get_pos()
  local d = minetest.registered_nodes[minetest.get_node({x = p.x, y = p.y + 0.3, z = p.z}).name]
  answer(id, {wet = d ~= nil and d.liquidtype ~= nil and d.liquidtype ~= "none", x = p.x, z = p.z, yaw = me():get_look_horizontal()})
end
"""


def with_wet(g):
    """The world's own copy of the test mod also says whether the feet are in water (then nobody walks normally)."""
    f = g.world / "worldmods" / "aiwood" / "init.lua"
    s, mark = f.read_text(), "local poll = 0\n"
    assert s.count(mark) == 1
    f.write_text(s.replace(mark, WET + mark))
    return g


def walk(g, tries, spots, seconds: float, dice) -> None:
    held, judge = (), detect.Walk()

    def keys(now):
        nonlocal held
        for k in held:
            if k not in now:
                g.key_up(k)
        for k in now:
            if k not in held:
                g.key_down(k)
        held = now

    end, legs, name = time.time() + seconds, 99, None
    while time.time() < end:
        s = g.cmd("wet")
        if legs >= 3 or s["wet"]:
            x, y, z, _ = spots[int(dice.integers(len(spots)))]
            g.cmd("place", x=x, y=y + 0.51, z=z, yaw=0.0, pitch=DOWN)
            g.cmd("time", tod=float(dice.uniform(0.32, 0.68)))
            time.sleep(1.2)  # the land there appears
            s, legs = g.cmd("wet"), 0
        g.cmd("look", yaw=float(dice.uniform(0, 2 * math.pi)), pitch=DOWN)
        time.sleep(0.25)
        name = str(dice.choice(["w", "w", "w+a", "w+d"]))
        judge.reset()
        tries.drop()
        keys(KEYS[name])
        t0, wet = time.time(), 0
        stop = t0 + float(dice.uniform(3, 8))
        while time.time() < min(stop, end):
            t = time.time()
            full = g.shot()[..., ::-1].copy()
            s = g.cmd("wet")
            pos = np.array([s["x"], -s["z"]]) / PX + dice.normal(0, SHAKE, 2)
            judge.add(t, pos, cv2.resize(full, (160, 90)))
            seen = judge.judge()
            cam = -math.degrees(s["yaw"]) % 360
            tries.look(t, full, name, cam, pos, seen["stuck"], seen["wall"], walking=not s["wet"])  # fmt: skip
            wet = wet + 1 if s["wet"] else 0
            if seen["stuck"] or wet >= 2:
                break
            time.sleep(max(0.0, LOOK_S - (time.time() - t)))
        keys(())
        legs += 1
    tries.drop()


def main() -> None:
    from game import Game

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--display", default=":81")
    ap.add_argument("--places", type=int, default=2, help="pieces of land a world")
    ap.add_argument("--seconds", type=float, default=70, help="of walking in each")
    ap.add_argument("--third", action="store_true", help="seen from behind, with the round map, as in open_world/walk.py")
    a = ap.parse_args()
    if a.third:
        sys.path.insert(0, str(HERE.parent / "open_world"))
        from world import World as Game  # noqa: F811
    lo, hi = map(int, (a.seeds + "-" + a.seeds).split("-")[:2])
    for seed in range(lo, hi + 1):
        out = Path(a.out) / str(seed)
        if (out / "done.json").exists():
            continue
        if out.exists():
            raise SystemExit(f"{out} is half finished: look why, then remove it")
        t, dice = time.time(), np.random.default_rng(seed)
        tries = Tries(out, area=str(seed))
        with tempfile.TemporaryDirectory(prefix="obstacles-") as tmp:
            with with_wet(Game(tmp, seed, display=a.display, port=30000 + int(a.display[1:]))) as g:  # fmt: skip
                g.cmd("hold", item="")
                left = a.places
                for _ in range(12):
                    if not left:
                        break
                    cx, cz = (int(v) for v in dice.integers(-900, 900, 2))
                    spots = g.cmd("survey", x=cx, z=cz, r=48, seed=seed, spots=60, timeout=150).get("spots") or []  # fmt: skip
                    if len(spots) < 30:
                        continue  # nearly all water
                    walk(g, tries, spots, a.seconds, dice)
                    left -= 1
        n = tries.close()
        (out / "done.json").write_text(json.dumps(n))
        print(json.dumps({"world": seed, **n, "seconds": round(time.time() - t)}), flush=True)  # fmt: skip


if __name__ == "__main__":
    main()
