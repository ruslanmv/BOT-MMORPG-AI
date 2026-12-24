"""Shortest walkable route across a Flare map from its collision layer (docs/flare-quest-v2.md).

The teacher for the quest lesson uses the map itself, as a player who knows the way would. Tile moves become keys:
in Flare's angled view S = (+1,+1), D = (+1,-1), A = (-1,+1), W = (-1,-1); S+D = +x, S+A = +y, W+A = -x, W+D = -y.
  python3 devtools/flare_quest/route.py /usr/share/games/flare/mods/empyrean_campaign/maps/river_trail.txt 7,5 78,26
"""

from __future__ import annotations

import json
import re
import sys
from collections import deque

KEYS = {
    (1, 0): "s+d",
    (0, 1): "s+a",
    (1, 1): "s",
    (1, -1): "d",
    (0, -1): "w+d",
    (-1, 0): "w+a",
    (-1, -1): "w",
    (-1, 1): "a",
}


def collision(path: str):
    s = open(path).read()
    for b in s.split("[layer]")[1:]:
        if re.search(r"type=collision", b):
            data = b.split("data=")[1].strip().split("\n\n")[0]
            return [
                r.rstrip(",").split(",")
                for r in data.strip().split("\n")
                if r.strip() and not r.startswith("[")
            ]
    raise ValueError("no collision layer")


def route(coll, start, goal):
    h, w = len(coll), len(coll[0])
    free = lambda x, y: 0 <= x < w and 0 <= y < h and coll[y][x] == "0"  # noqa: E731
    q, prev = deque([start]), {start: None}
    while q:
        p = q.popleft()
        if p == goal:
            break
        for dx, dy in KEYS:
            n = (p[0] + dx, p[1] + dy)
            if (
                n in prev
                or not free(*n)
                or (dx and dy and not (free(p[0] + dx, p[1]) and free(p[0], p[1] + dy)))
            ):
                continue
            prev[n] = p
            q.append(n)
    if goal not in prev:
        return None
    out, cur = [], goal
    while cur:
        out.append(cur)
        cur = prev[cur]
    return out[::-1]


if __name__ == "__main__":
    m, a, b = (
        sys.argv[1],
        tuple(map(int, sys.argv[2].split(","))),
        tuple(map(int, sys.argv[3].split(","))),
    )
    p = route(collision(m), a, b)
    segs = []
    for u, v in zip(p, p[1:]):
        d = (v[0] - u[0], v[1] - u[1])
        if segs and segs[-1][0] == d:
            segs[-1][1] += 1
        else:
            segs.append([d, 1])
    print(
        json.dumps(
            {
                "tiles": len(p),
                "plan": ",".join(f"{KEYS[tuple(d)]}:{n / 4:.2f}" for d, n in segs),
            }
        )
    )
