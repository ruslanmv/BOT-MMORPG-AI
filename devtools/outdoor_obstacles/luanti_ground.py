"""Lessons for the eyes without walking: the practice world itself knows the ground, so every picture gets exact answers.

    python devtools/outdoor_obstacles/luanti_ground.py --seeds 21161-21170 --out .dev-data/nav_data/luanti-ground --display :91

She is put on the ground, looks somewhere, and for the ways 45 degrees left, ahead and 45 degrees right the world says what a walker meets:
open (nothing for 6 m), wall (higher than one step within 4 m) or edge (down more than 3 m within 4.5 m). Anything else gets no answer:
water (the round map shows it), a wall a little further away, unloaded land. Written like the walking lessons (tries.jsonl).
heights.json adds for each picture: is there water on each of the three ways, and the height of the ground (metres against her feet, "wet" is
water, null is not known) after 1 to 8 m in nine directions (TURNS). The worlds are not the same twice (trees), so pictures and answers belong
to one visit.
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
sys.path[:0] = [str(HERE), str(HERE.parent / "luanti_wood"), str(HERE.parent / "open_world")]  # fmt: skip
from tries import SIZE  # noqa: E402

OPS = """
local function stops(x, y, z)
  local n = minetest.get_node({x = math.floor(x + 0.5), y = y, z = math.floor(z + 0.5)}).name
  if n == "ignore" then return nil end
  local d = minetest.registered_nodes[n]
  if d and d.liquidtype and d.liquidtype ~= "none" then return "wet" end
  return d ~= nil and d.walkable and n ~= "default:snow"
end
-- one way: feet stand in the cell y (the cell above the ground)
local function way(x, y, z, yaw, wide)
  local dx, dz = -math.sin(yaw), math.cos(yaw)
  for i = 1, 24 do
    local s = i * 0.25
    local a, b = x + dx * s + dz * wide, z + dz * s - dx * wide
    local at, head, over = stops(a, y, b), stops(a, y + 1, b), stops(a, y + 2, b)
    if at == nil or head == nil then return "none", s end
    if at == "wet" then return "wet", s end
    if head == true or (at == true and over == true) then return "wall", s end
    if at == true then y = y + 1
    else
      local down = 0
      while down <= 40 do
        local u = stops(a, y - 1, b)
        if u == nil then return "none", s end
        if u == "wet" then return down > 3 and "edge" or "wet", s end
        if u == true then break end
        y, down = y - 1, down + 1
      end
      if down > 3 then return "edge", s end
    end
  end
  return "open", 6
end
function ops.ways(id, o) -- what a body 0.6 m wide meets first
  local out = {}
  for _, q in ipairs(o.at) do
    local row = {}
    for _, rel in ipairs({-45, 0, 45}) do
      local k, s = "open", 6
      for _, wide in ipairs({-0.3, 0, 0.3}) do
        local k2, s2 = way(q[1], q[2] + 1, q[3], q[4] - math.rad(rel), wide)
        if s2 < s or (s2 == s and k == "open") then k, s = k2, s2 end
      end
      row[#row + 1] = {k, s}
    end
    out[#out + 1] = row
  end
  answer(id, {ways = out})
end
function ops.heights(id, o) -- follow the ground: up over what stands there, down to what is below
  local out = {}
  for _, q in ipairs(o.at) do
    local all = {}
    for _, rel in ipairs(o.turns) do
      local yaw, row, h = q[4] - math.rad(rel), {}, 0
      local dead = nil
      for i = 1, o.steps * 2 do
        if not dead then
          local a, b, y = q[1] - math.sin(yaw) * i * 0.5, q[3] + math.cos(yaw) * i * 0.5, q[2] + 1
          local u = stops(a, y + h, b)
          if u == nil then dead = "none"
          elseif u == "wet" then dead = "wet"
          elseif u == true then
            while u == true and h < o.far do h = h + 1; u = stops(a, y + h, b) end
          else
            while h > -o.far do
              u = stops(a, y + h - 1, b)
              if u == nil then dead = "none" break end
              if u == "wet" then dead = "wet" break end
              if u == true then break end
              h = h - 1
            end
          end
        end
        if i % 2 == 0 then row[#row + 1] = dead or h end
      end
      all[#all + 1] = row
    end
    out[#out + 1] = all
  end
  answer(id, {heights = out})
end
"""
TURNS, STEPS, FAR = (-60, -45, -30, -15, 0, 15, 30, 45, 60), 8, 9
NEAR = {"wall": 4.0, "edge": 4.5}
RELS = (-45, 0, 45)


def label(kind: str, metres: float):
    """The answer for one way, None when the lesson should leave it out."""
    if kind == "open":
        return "open"
    return kind if metres <= NEAR.get(kind, -1) else None


def choose(ways, dice, most: int) -> list:
    """Which of the many places are photographed: a third with an edge near, a third with a wall, a third with an open way only."""
    kinds = [{label(*w) for w in row} for row in ways]
    a = [i for i, k in enumerate(kinds) if "edge" in k]
    b = [i for i, k in enumerate(kinds) if "wall" in k and "edge" not in k]
    c = [i for i, k in enumerate(kinds) if "open" in k and not k & {"wall", "edge"}]
    out = []
    for group in (a, b, c):
        out += [int(i) for i in dice.permutation(group)[: most // 3]]
    return [int(i) for i in dice.permutation(out)]


def with_ways(g):
    f = g.world / "worldmods" / "aiwood" / "init.lua"
    s, mark = f.read_text(), "local poll = 0\n"
    assert s.count(mark) == 1
    f.write_text(s.replace(mark, OPS + mark))
    return g


def land(g, spots, dice, out: Path, rows: list, most: int, more: dict) -> None:
    at = [[x + 0.0, y, z + 0.0, float(dice.uniform(0, 2 * math.pi))] for x, y, z, _ in spots for _ in range(6)]  # fmt: skip
    ways = g.cmd("ways", at=at, timeout=60)["ways"]
    seen = []
    for i in choose(ways, dice, most):
        x, y, z, yaw = at[i]
        if not g.cmd("place", x=x, y=y + 0.51, z=z, yaw=yaw, pitch=float(dice.uniform(0.08, 0.3)))["ok"]:  # fmt: skip
            continue
        time.sleep(0.45)  # she has landed and the land is drawn
        name = f"{len(rows):06d}.jpg"
        cv2.imwrite(str(out / name), cv2.resize(g.shot()[..., ::-1], SIZE, interpolation=cv2.INTER_AREA), [cv2.IMWRITE_JPEG_QUALITY, 90])  # fmt: skip
        rows.append([{"file": name, "label": n, "rel": r, "metres": w[1], "at": [round(x, 1), y, round(z, 1)]} for r, w in zip(RELS, ways[i]) if (n := label(*w))])  # fmt: skip
        seen.append((name, at[i], [w[0] == "wet" for w in ways[i]]))
    if seen:
        got = g.cmd("heights", at=[s[1] for s in seen], turns=list(TURNS), steps=STEPS, far=FAR, timeout=90)["heights"]  # fmt: skip
        for (name, _, wet), h in zip(seen, got):
            more[name] = {"wet": wet, "heights": [[None if v == "none" else v for v in way] for way in h]}  # fmt: skip


def main() -> None:
    from world import World

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--display", default=":91")
    ap.add_argument("--places", type=int, default=4, help="pieces of land a world")
    ap.add_argument("--pictures", type=int, default=90, help="in each")
    a = ap.parse_args()
    lo, hi = map(int, (a.seeds + "-" + a.seeds).split("-")[:2])
    for seed in range(lo, hi + 1):
        out = Path(a.out) / str(seed)
        if (out / "done.json").exists():
            continue
        out.mkdir(parents=True)  # half finished: look why, then remove it
        t, dice, rows, more = time.time(), np.random.default_rng(seed), [], {}
        with tempfile.TemporaryDirectory(prefix="ground-") as tmp:
            with with_ways(World(tmp, seed, display=a.display, port=30000 + int(a.display[1:]))) as g:  # fmt: skip
                g.cmd("hold", item="")
                left = a.places
                for _ in range(14):
                    if not left:
                        break
                    cx, cz = (int(v) for v in dice.integers(-900, 900, 2))
                    spots = g.cmd("survey", x=cx, z=cz, r=48, seed=seed, spots=250, tries=1200, timeout=150).get("spots") or []  # fmt: skip
                    if len(spots) < 80:
                        continue
                    g.cmd("time", tod=float(dice.uniform(0.32, 0.68)))
                    x, y, z, _ = spots[0]
                    g.cmd("place", x=x, y=y + 0.51, z=z, yaw=0.0, pitch=0.2)
                    time.sleep(2.5)  # the land there appears
                    land(g, spots, dice, out, rows, a.pictures, more)
                    left -= 1
        flat = [r for row in rows for r in row]
        (out / "tries.jsonl").write_text("".join(json.dumps(r) + "\n" for r in flat))
        (out / "heights.json").write_text(json.dumps(more))
        n = {k: sum(r["label"] == k for r in flat) for k in ("open", "wall", "edge")}
        (out / "done.json").write_text(json.dumps(n))
        print(json.dumps({"world": seed, "pictures": len(rows), **n, "seconds": round(time.time() - t)}), flush=True)  # fmt: skip


if __name__ == "__main__":
    main()
