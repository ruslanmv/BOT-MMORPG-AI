"""A maze to walk in: our seeded layout built inside Luanti, first person, real keys and mouse (dev only).

    with MazeWorld(tmp, Maze(31001)) as w:
        w.put(w.maze.start, 0); rgb = w.shot()      # the player gets shot() and the keys, nothing else
        w.shut(w.maze.reroute_edge())               # a wall across a corridor, while playing

``put``, ``shut`` and ``where`` are for tests, labels and the referee. Built on devtools/luanti_wood/game.py.
"""

from __future__ import annotations

import json
import math
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "luanti_wood")]
from game import Game  # noqa: E402
from maze import STEP, Maze  # noqa: E402

YAW = (
    -math.pi / 2,
    math.pi / 2,
    0.0,
    math.pi,
)  # looking east (+x), west, north (+z), south


class MazeWorld(Game):
    def __init__(self, folder, maze: Maze, **kw):
        kw.setdefault("view_range", 60)
        flags = "nocaves,nodungeons,nodecorations,light,biomes"
        kw["extra"] = {
            "mg_flags": flags,
            "mgflat_spflags": "nolakes,nohills,nocaverns",
            **(kw.get("extra") or {}),
        }
        super().__init__(folder, maze.seed, mapgen="flat", **kw)
        self.maze, self.q = maze, 0
        shutil.copytree(HERE / "aimaze", self.world / "worldmods" / "aimaze")
        with open(self.world / "world.mt", "a") as f:
            f.write("load_mod_aimaze = true\n")

    def start(self):
        super().start()
        self.build(self.maze)
        return self

    def build(self, maze: Maze):
        """Put this maze where the last one stood (much faster than starting the game again)."""
        self.maze = maze
        w, h = maze.size()
        walls = [[x, z, f"default:{t}"] for x, z, t in self.maze.blocks()]
        self.ask(
            "build",
            timeout=60,
            w=w,
            h=h,
            walls=walls,
            marks=[list(m) for m in self.maze.marks()],
        )

    def ask(self, op, timeout=20.0, **kw) -> dict:
        self.q += 1
        ans, tmp = self.world / f"maze-ans-{self.q}.json", self.world / "maze-cmd.tmp"
        tmp.write_text(json.dumps({"id": self.q, "op": op, **kw}))
        tmp.replace(self.world / "maze-cmd.json")
        t = time.time()
        while time.time() - t < timeout:
            if ans.exists():
                r = json.loads(ans.read_text())
                ans.unlink()
                if "error" in r:
                    raise RuntimeError(f"aimaze {op}: {r['error']}")
                return r
            time.sleep(0.01)
        raise TimeoutError(f"aimaze {op}")

    def put(self, cell, way: int, turn: float = 0.0, side=(0.0, 0.0)):
        x, z = self.maze.centre(cell)
        self.ask("put", x=x + side[0], z=z + side[1], yaw=YAW[way] + turn)

    def shut(self, e, open=False):  # noqa: A002 - says what it does
        self.ask("shut", at=[list(b) for b in self.maze.edge_blocks(e)], open=open)

    def cell(self):
        """The referee's answer: which cell the player stands in (None on a wall line)."""
        p = self.ask("where")
        c = tuple(
            int(math.floor((v + 0.5 - self.maze.wall) / self.maze.pitch))
            for v in (p["x"], p["z"])
        )
        return c if c in set(self.maze.cells()) else None


__all__ = ["MazeWorld", "STEP", "YAW"]
