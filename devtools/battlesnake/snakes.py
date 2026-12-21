"""Local Battlesnake bots (official HTTP API), development only. Standard library only.

python3 snakes.py random 8001   # random move
python3 snakes.py safe 8002     # any move that does not hit a wall or a body
python3 snakes.py planner 8003  # ours: room (flood fill), head-to-head safety, food when needed
"""

from __future__ import annotations

import json
import os
import random
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

MOVES = {"up": (0, 1), "down": (0, -1), "left": (-1, 0), "right": (1, 0)}


def safe_moves(state):
    board, me = state["board"], state["you"]
    head = me["head"]
    blocked = {(p["x"], p["y"]) for s in board["snakes"] for p in s["body"][:-1]}
    out = []
    for m, (dx, dy) in MOVES.items():
        x, y = head["x"] + dx, head["y"] + dy
        if (
            0 <= x < board["width"]
            and 0 <= y < board["height"]
            and (x, y) not in blocked
        ):
            out.append(m)
    return out


def _flood(start, blocked, w, h, limit):
    seen, todo = {start}, [start]
    while todo and len(seen) < limit:
        x, y = todo.pop()
        for dx, dy in MOVES.values():
            n = (x + dx, y + dy)
            if 0 <= n[0] < w and 0 <= n[1] < h and n not in blocked and n not in seen:
                seen.add(n)
                todo.append(n)
    return len(seen)


def _food_dist(start, food, blocked, w, h):
    """Steps to the nearest food by BFS (99 if none reachable)."""
    if not food:
        return 99
    seen, frontier, d = {start}, [start], 0
    while frontier:
        if any(p in food for p in frontier):
            return d
        nxt = []
        for x, y in frontier:
            for dx, dy in MOVES.values():
                n = (x + dx, y + dy)
                if (
                    0 <= n[0] < w
                    and 0 <= n[1] < h
                    and n not in blocked
                    and n not in seen
                ):
                    seen.add(n)
                    nxt.append(n)
        frontier, d = nxt, d + 1
    return 99


def planner_move(state):
    board, me = state["board"], state["you"]
    w, h = board["width"], board["height"]
    head = (me["head"]["x"], me["head"]["y"])
    blocked = {(p["x"], p["y"]) for s in board["snakes"] for p in s["body"][:-1]}
    rivals = [s for s in board["snakes"] if s["id"] != me["id"]]
    danger = set()  # squares a rival of equal or greater length could also enter
    for r in rivals:
        if r["length"] >= me["length"]:
            rx, ry = r["head"]["x"], r["head"]["y"]
            danger |= {(rx + dx, ry + dy) for dx, dy in MOVES.values()}
    food = {(f["x"], f["y"]) for f in board["food"]}
    longest_rival = max((r["length"] for r in rivals), default=0)
    hungry = me["health"] < 40 or me["length"] <= longest_rival + 1
    best, best_key = None, None
    for m, (dx, dy) in MOVES.items():
        t = (head[0] + dx, head[1] + dy)
        if not (0 <= t[0] < w and 0 <= t[1] < h) or t in blocked:
            continue
        room = _flood(t, blocked | {head}, w, h, limit=w * h)
        key = (
            room >= me["length"],  # never walk into a pocket smaller than our body
            t not in danger,  # avoid losing head-to-heads
            -_food_dist(t, food, blocked, w, h) if hungry else 0,
            room,
        )
        if best_key is None or key > best_key:
            best, best_key = m, key
    return best or "up"


def choose(kind, state, rnd):
    if kind == "random":
        return rnd.choice(list(MOVES))
    if kind == "safe":
        return rnd.choice(safe_moves(state) or list(MOVES))
    if kind == "planner":
        return planner_move(state)
    raise ValueError(kind)


def make_handler(kind, rnd):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, obj):
            body = json.dumps(obj).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._send(
                {
                    "apiversion": "1",
                    "author": "botmmo-dev",
                    "color": "#3366ff",
                    "head": "default",
                    "tail": "default",
                }
            )

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            state = json.loads(self.rfile.read(n) or b"{}")
            if self.path.rstrip("/").endswith("move"):
                self._send({"move": choose(kind, state, rnd)})
            else:
                self._send({})

    return H


if __name__ == "__main__":
    kind, port = sys.argv[1], int(sys.argv[2])
    # loopback by default; the hosted snake sets BIND=0.0.0.0 (devtools/battlesnake/space)
    bind = os.environ.get("BIND", "127.0.0.1")
    ThreadingHTTPServer(
        (bind, port), make_handler(kind, random.Random(port))
    ).serve_forever()
