"""The Luanti trial (README.md): chests in free land, a walker that goes to them, pictures that label themselves. Dev only.

    python devtools/chest_eyes/luanti_chests.py --seeds 63001-63030 --out .dev-data/chest-eyes/train --display :81
    python devtools/chest_eyes/luanti_chests.py --seeds 64001-64010 --out .dev-data/chest-eyes/test --score      # every look, with the game's own answer

The walker presses real keys and never turns the camera while walking, as the explorer does. The position stands in for the minimap: 1 map pixel is 2 metres,
a little shaky. Each world has one piece of land with chests and one without. ``--score`` asks the game what is really in view, for scoring only.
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
sys.path[:0] = [str(HERE), str(HERE.parent / "outdoor_obstacles"), str(HERE.parent / "outdoor_map"), str(HERE.parent / "luanti_wood")]  # fmt: skip
import detect  # noqa: E402
from looks import SIZE, Looks, turn, way_to  # noqa: E402
from luanti_walk import WET  # noqa: E402

PX, SHAKE, LOOK_S, DOWN = 2.0, 0.25, 0.4, 0.2
FOV = 2 * math.degrees(math.atan(math.tan(math.radians(36)) * 16 / 9))
AT_M = 2.6  # the game's prompt would be on the screen
WALK = {0: ("w",), 45: ("w", "d"), 90: ("d",), 135: ("s", "d"), 180: ("s",), -135: ("s", "a"), -90: ("a",), -45: ("w", "a")}  # fmt: skip
LUA = (
    WET
    + """
local chests = {}
function ops.chests(id, o)
  for _, q in ipairs(chests) do minetest.remove_node(q) end
  chests = {}
  for i, q in ipairs(o.at or {}) do
    local p = {x = q[1], y = q[2] + 1, z = q[3]}
    if minetest.registered_nodes[minetest.get_node(p).name].buildable_to then
      minetest.set_node(p, {name = "default:chest", param2 = i % 4})
      chests[#chests + 1] = p
    end
  end
  answer(id, {at = chests})
end
function ops.feet(id, o) answer(id, {y = me():get_pos().y}) end
-- For scoring only: which chests are in view, straight from the eye, and how far
function ops.inview(id, o)
  local eye, out = eye_of(me()), {}
  for _, q in ipairs(chests) do
    local seen = false
    for _, up in ipairs({0.3, 0, -0.3}) do
      local ray = minetest.raycast(eye, {x = q.x, y = q.y + up, z = q.z}, false, true)
      for hit in ray do
        local u = hit.under
        if u.x == q.x and u.y == q.y and u.z == q.z then seen = true; break end
        local d = minetest.registered_nodes[minetest.get_node(u).name]
        if not d or (d.walkable or d.liquidtype ~= "none") then break end
      end
      if seen then break end
    end
    if seen then out[#out + 1] = {x = q.x, z = q.z, up = q.y - eye.y, away = vector.distance(eye, q)} end
  end
  answer(id, {seen = out})
end
"""
)


def with_chests(g):
    f = g.world / "worldmods" / "aiwood" / "init.lua"
    s, mark = f.read_text(), "local poll = 0\n"
    assert s.count(mark) == 1
    f.write_text(s.replace(mark, LUA + mark))
    return g


def down(q, here, cam) -> float:
    """How far from the top of the picture the middle of the chest is, 0..1; outside of that it is not in the picture (found missing after the first test)."""
    flat, side = math.dist(here, (q["x"], -q["z"])), math.radians(turn(way_to(here, (q["x"], -q["z"])), cam))  # fmt: skip
    ahead, up = flat * math.cos(side), q["up"]
    c, s = math.cos(DOWN), math.sin(DOWN)
    depth, high = ahead * c - up * s, up * c + ahead * s
    return round(0.5 - high / max(depth, 0.01) / (2 * math.tan(math.radians(36))), 3)


class Walker:
    def __init__(self, g, looks, out: Path, score: bool, dice):
        self.g, self.looks, self.out, self.score, self.dice = g, looks, out, score, dice
        self.held, self.n, self.next, self.reached = (), 0, 0.0, 0
        self.audit, self.seen = False, {}

    def keys(self, now) -> None:
        for k in self.held:
            if k not in now:
                self.g.key_up(k)
        for k in now:
            if k not in self.held:
                self.g.key_down(k)
        self.held = now

    def leg(self, start, cam: float, goal=None, seconds: float = 14.0) -> None:
        """Walk from a spot, the camera fixed at ``cam``, to a chest or anywhere."""
        g, dice = self.g, self.dice
        yaw = -math.radians(cam)
        if not g.cmd("place", x=start[0], y=start[1] + 0.51, z=start[2], yaw=yaw, pitch=DOWN).get("ok"):  # fmt: skip
            return
        g.cmd("time", tod=float(dice.uniform(0.32, 0.68)))
        time.sleep(1.3)
        judge, t0, any_way, wet = detect.Walk(), time.time(), int(dice.choice(list(WALK))), 0  # fmt: skip
        while time.time() - t0 < seconds:
            t = time.time()
            full = g.shot()[..., ::-1].copy()
            s = g.cmd("wet")
            here = np.array([s["x"], -s["z"]])
            pos = here / PX + dice.normal(0, SHAKE, 2)
            wet = wet + 1 if s["wet"] else 0
            if wet >= 2:
                break
            if self.score:
                self.keep(t, full, cam, here)
            else:
                n = len(self.looks.kept)
                self.looks.look(t, full, cam, pos)
                if self.audit and len(self.looks.kept) > n:
                    self.seen[round(t, 2)] = [round(way_to(here, (q["x"], -q["z"])), 1) for q in g.cmd("inview")["seen"] or []]  # fmt: skip
            # beside it, not above or below it on a cliff
            if goal is not None and math.dist(here, goal[:2]) < AT_M and abs(g.cmd("feet")["y"] - goal[2]) < 2.5:  # fmt: skip
                if not self.score:
                    self.looks.found("chest", t, pos)
                self.reached += 1
                break
            judge.add(t, pos, cv2.resize(full, (160, 90)))
            if judge.judge()["stuck"]:
                break
            rel = any_way if goal is None else turn(way_to(here, goal[:2]), cam)
            self.keys(WALK[min(WALK, key=lambda k: abs(turn(k, rel)))])
            time.sleep(max(0.0, LOOK_S - (time.time() - t)))
        self.keys(())
        self.looks.kept = [] if goal is not None else self.looks.kept  # never reached: nobody knows  # fmt: skip

    def keep(self, t, full, cam, here) -> None:
        if t < self.next:
            return
        self.next = t + 1.2
        seen = self.g.cmd("inview")["seen"] or []
        row = {"file": f"{self.n:06d}.jpg", "cam": round(cam, 1),
               "seen": [{"way": round(way_to(here, (q["x"], -q["z"])), 1), "metres": round(q["away"], 1), "down": down(q, here, cam)} for q in seen]}  # fmt: skip
        self.out.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(self.out / row["file"]), cv2.resize(full, SIZE, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 88])  # fmt: skip
        with (self.out / "truth.jsonl").open("a") as f:
            f.write(json.dumps(row) + "\n")
        self.n += 1


def land(g, seed, dice):
    for _ in range(15):
        cx, cz = (int(v) for v in dice.integers(-900, 900, 2))
        spots = g.cmd("survey", x=cx, z=cz, r=44, seed=seed, spots=70, timeout=150).get("spots") or []  # fmt: skip
        if len(spots) >= 40:
            return spots
    raise RuntimeError("no land found")


def world(g, w: Walker, seed: int, seconds: float, dice) -> None:
    spots = land(g, seed, dice)
    at = []
    for q in spots:  # chests stand apart, so that one of them is meant
        if len(at) < 7 and all(math.dist((q[0], q[2]), (p[0], p[2])) > 22 for p in at):
            at.append(q)
    at = g.cmd("chests", at=[q[:3] for q in at])["at"]
    end = time.time() + seconds * 0.65
    while time.time() < end:
        c = at[int(dice.integers(len(at)))]
        near = [
            q
            for q in spots
            if 8 < math.dist((q[0], q[2]), (c["x"], c["z"])) < 44
            and abs(q[1] - c["y"]) < 9
        ]
        if not near:
            continue
        q = near[int(dice.integers(len(near)))]
        way = way_to((q[0], -q[2]), (c["x"], -c["z"]))
        w.leg(q, (way + float(dice.uniform(-44, 44))) % 360, (c["x"], -c["z"], c["y"]))
    spots = land(g, seed + 1, dice)
    g.cmd("chests", at=[])
    w.looks.kept, w.looks.finds = [], []
    end = time.time() + seconds * 0.35
    while time.time() < end:
        q = spots[int(dice.integers(len(spots)))]
        w.leg(q, float(dice.uniform(0, 360)), seconds=6)


def main() -> None:
    from game import Game

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--display", default=":81")
    ap.add_argument("--seconds", type=float, default=150)
    ap.add_argument("--score", action="store_true")
    ap.add_argument(
        "--audit",
        action="store_true",
        help="also write which labelled chests were really in view",
    )
    a = ap.parse_args()
    lo, hi = map(int, (a.seeds + "-" + a.seeds).split("-")[:2])
    for seed in range(lo, hi + 1):
        out = (Path(a.out) / str(seed)).resolve()
        if (out / "done.json").exists():
            continue
        if out.exists():
            raise SystemExit(f"{out} is half finished: look why, then remove it")
        t, dice = time.time(), np.random.default_rng(seed)
        looks = Looks(out, str(seed), FOV, none_each=40)
        with tempfile.TemporaryDirectory(prefix="chests-") as tmp:
            with with_chests(Game(tmp, seed, display=a.display, port=30000 + int(a.display[1:]))) as g:  # fmt: skip
                g.cmd("hold", item="")
                w = Walker(g, looks, out, a.score, dice)
                w.audit = a.audit
                world(g, w, seed, a.seconds, dice)
        n = {"looks": w.n} if a.score else looks.close()
        n["reached"] = w.reached
        if a.audit:
            (out / "audit.json").write_text(json.dumps(w.seen))
        (out / "done.json").write_text(json.dumps(n))
        print(json.dumps({"world": seed, **n, "seconds": round(time.time() - t)}), flush=True)  # fmt: skip


if __name__ == "__main__":
    main()
