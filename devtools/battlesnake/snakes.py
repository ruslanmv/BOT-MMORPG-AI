"""Local Battlesnake bots (official HTTP API), development only. Standard library only.

    python3 snakes.py random 8001   # random move
    python3 snakes.py safe 8002     # any move that does not hit a wall or a body
"""

from __future__ import annotations

import json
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
        if 0 <= x < board["width"] and 0 <= y < board["height"] and (x, y) not in blocked:
            out.append(m)
    return out


def choose(kind, state, rnd):
    if kind == "random":
        return rnd.choice(list(MOVES))
    if kind == "safe":
        return rnd.choice(safe_moves(state) or list(MOVES))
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
            self._send({"apiversion": "1", "author": "botmmo-dev", "color": "#3366ff", "head": "default", "tail": "default"})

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
    ThreadingHTTPServer(("127.0.0.1", port), make_handler(kind, random.Random(port))).serve_forever()
