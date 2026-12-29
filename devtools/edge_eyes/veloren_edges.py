"""The same pictures and labels as luanti_edges.py, from Veloren: does what was learned in Luanti carry over? (rule: README.md; dev only)

    python devtools/edge_eyes/veloren_edges.py --seeds 2801-2802 --out <folder> --root H:/botmmo/vel-worlds --home H:/botmmo/pilot-user

On the PC, in our own offline world, nobody else can join. Nothing has to be built: the headless player (questbot) walks around and tells the true height of the
ground around it; a moment later the picture window (pilot) is put on the same spot and looks. One world and two characters at a time, about --minutes a world.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from collections import deque
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "veloren"), str(HERE.parent / "windows_pc")]  # fmt: skip
import luanti_edges as e  # noqa: E402

R = 12  # questbot tells the ground (2R+1) x (2R+1) blocks around the feet
BACK = 9.0  # the camera stands further behind than in Luanti
WALL, DEEP = (
    7,
    -13,
)  # questbot's words for "higher than I look" and "deeper than I look"


def ground(obs: dict):
    """Heights from the feet as [y, x]. Water is unknown: how high its surface lies is not told, and it breaks a fall."""
    h = np.array(obs["h"], float).reshape(2 * R + 1, 2 * R + 1)
    return np.where(np.array(obs["w"]).reshape(h.shape) > 0, np.nan, h)


def spot(obs: dict) -> tuple:
    """Where the feet are on that field, as edge() counts (a block reaches half a metre around its number)."""
    return tuple(v - math.floor(v) + R - 0.5 for v in obs["pos"][:2])


def ways(high, x: float, y: float, heading: float) -> list:
    """The three ways: left ahead, ahead, right ahead. Veloren's heading grows to the right, edge()'s to the left."""
    return [e.edge(high, x, y, -heading - math.radians(w)) for w in e.WAYS]


def looks(high, x: float, y: float, dice, tries: int = 24) -> list:
    """Up to two headings from this spot: one with an edge, one without; with room for the camera."""
    out = {}
    for _ in range(tries):
        heading = dice.uniform(-math.pi, math.pi)
        if not e.room(high, x, y, -heading, 0.2, BACK):
            continue
        got = ways(high, x, y, heading)
        if sum(k == "unknown" for k, _ in got) > 1:
            continue
        out.setdefault(any(k == "edge" and s <= 6 for k, s in got), (heading, got))
    return [out[k] for k in sorted(out, reverse=True)]


def world(bot, eyes, out: Path, dice, seconds: float, want: int, clock=time) -> list:
    """Walk, look back, keep pictures. ``bot``: quest_env.Bot, ``eyes``: picture_env.Window (or stand-ins in the test)."""
    import cv2

    rows, todo, kept = [], deque(), []
    end, goal_at, goal = clock.time() + seconds, 0.0, None
    eyes.send(safe=True)
    while clock.time() < end and len(rows) < want:
        o = bot.wait_obs(5)
        if o is None:
            break
        now, p = clock.time(), o["pos"]
        if now > goal_at or goal and math.dist(p[:2], goal[:2]) < 8:
            a = dice.uniform(-math.pi, math.pi)
            goal = [p[0] + 200 * math.sin(a), p[1] + 200 * math.cos(a), p[2]]
            bot.send(sub=goal)
            goal_at = now + 40
        t = o.get("teacher")
        bot.send(mv=t[:2] if t else [math.sin(now), math.cos(now)], jump=bool(t and t[2] > 0.6))  # fmt: skip
        if o["ground"] and not o["water"] and all(math.dist(p, k) > 4 for k in kept):
            high = ground(o)
            views = looks(high, *spot(o), dice)
            # an edge is rare, flat land is not: a spot without one is kept only now and then
            if views and (any(k == "edge" for _, g in views for k, _ in g) or dice.random() < 0.15):  # fmt: skip
                kept.append(p)
                todo.append((p, o, views))
        # the headless player must have left the spot, or it stands in the picture
        if not todo or math.dist(todo[0][0], p) < 14:
            continue
        q, was, views = todo.popleft()
        eyes.send(go=q)
        clock.sleep(1.2)
        for heading, _ in views:
            down = round(dice.uniform(0.0, 0.25), 3)
            eyes.send(look=[math.sin(heading), math.cos(heading)])
            clock.sleep(0.2)
            eyes.send(pitch=down)
            clock.sleep(0.6)
            f = eyes.next()
            if f is None:
                return rows
            if f.dead or math.dist(f.pos[:2], q[:2]) > 0.6 or abs(f.pos[2] - q[2]) > 1:
                continue
            # labelled again from where she really stands and looks
            dx, dy = f.pos[0] - q[0], f.pos[1] - q[1]
            x, y = spot(was)
            got = ways(ground(was), x + dx, y + dy, f.heading)
            name = f"{len(rows):04d}.png"
            cv2.imwrite(str(out / name), np.asarray(f.picture)[..., ::-1])
            rows.append({"file": name, "pos": [round(v, 2) for v in f.pos], "heading": round(f.heading, 4), "ways": got})  # fmt: skip
    return rows


def main() -> None:
    import gentle
    import picture_env as pe
    import quest_env as q

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--root", required=True)
    ap.add_argument("--home", required=True)
    ap.add_argument("--port", type=int, default=14260)
    ap.add_argument("--minutes", type=float, default=6)
    ap.add_argument("--pictures", type=int, default=120)
    a = ap.parse_args()
    lo, hi = map(int, (a.seeds + "-" + a.seeds).split("-")[:2])
    gentle.check_size(worlds=1, players=2)
    gentle.begin("edge pictures")
    for seed in range(lo, hi + 1):
        out = Path(a.out) / str(seed)
        if (out / "done.json").exists():
            continue
        out.mkdir(parents=True)
        t, bot = time.time(), None
        server = q.Server(seed, a.port, Path(a.root) / f"w{seed}", helper="eyes")
        try:
            with pe.Window(a.port, "eyes", Path(a.home), out / "client.log") as eyes:
                if pe.wait_until_in_game(eyes, 90) is None:
                    raise SystemExit("the picture window did not get into the game")
                bot = q.Bot(a.port, "feet", log=out / "feet.log")
                if bot.wait_obs(60) is None:
                    raise SystemExit(f"the headless player did not get into the game: {bot.dead}")  # fmt: skip
                rows = world(bot, eyes, out, random.Random(seed), a.minutes * 60, a.pictures)  # fmt: skip
        finally:
            if bot:
                bot.close()
            server.close()
        (out / "views.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
        n = {"world": seed, "pictures": len(rows), "edges": sum(k == "edge" for r in rows for k, _ in r["ways"]), "seconds": round(time.time() - t)}  # fmt: skip
        (out / "done.json").write_text(json.dumps(n))
        print(json.dumps(n), flush=True)


if __name__ == "__main__":
    main()
