"""Our open-world practice world: Luanti in third person with a goal marker and a round map (dev only).

Built on the wood player's kit (devtools/luanti_wood/game.py): a private virtual screen, REAL keys and mouse, a seeded
world. The player gets ``shot()`` and the keys; ``quest()`` and ``cmd()`` are for tests and recordings only.
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "luanti_wood"))
from game import Game  # noqa: E402


class World(Game):
    def __init__(self, folder, seed: int, *, third=True, **kw):
        kw["extra"] = {"enable_minimap": "true", "keymap_camera_mode": "KEY_KEY_C", "minimap_shape_round": "true", "keymap_minimap": "KEY_KEY_V", "node_highlighting": "none", **(kw.get("extra") or {})}  # fmt: skip
        super().__init__(folder, seed, **kw)
        self.third, self.q = third, 0
        shutil.copytree(HERE / "aiquest", self.world / "worldmods" / "aiquest")
        with open(self.world / "world.mt", "a") as f:
            f.write("load_mod_aiquest = true\n")

    def start(self):
        super().start()
        if self.third:
            self.tap(
                "c"
            )  # the game's own camera key: first person -> behind the character
            time.sleep(0.3)
        time.sleep(0.6)
        self.tap("v")  # the game's own map key
        return self

    def quest(self, op, timeout=20.0, **kw) -> dict:
        self.q += 1
        ans = self.world / f"quest-ans-{self.q}.json"
        tmp = self.world / "quest-cmd.tmp"
        tmp.write_text(json.dumps({"id": self.q, "op": op, **kw}))
        tmp.replace(self.world / "quest-cmd.json")
        t = time.time()
        while time.time() - t < timeout:
            if ans.exists():
                r = json.loads(ans.read_text())
                ans.unlink()
                if "error" in r:
                    raise RuntimeError(f"{op}: {r['error']}")
                return r
            time.sleep(0.01)
        raise TimeoutError(op)
