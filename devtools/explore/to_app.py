"""Copy the TESTED explorer into the app (src/bot_mmorpg/plugins/explorer/). The developer version stays here.

    python devtools/explore/to_app.py            # writes the app's copy from the version that passed its final
    python devtools/explore/to_app.py --check    # exit 1 if the app's copy was changed by hand

The files here may change every day; the app only ever gets a version that passed a final test. This script takes the
code from that commit, compares its fingerprints with the final's own list (docs/explore-results/frozen.json) and
refuses anything else. A better version reaches the app the same way: pass a new final, then change ``COMMIT``.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APP = ROOT / "src" / "bot_mmorpg" / "plugins" / "explorer"
COMMIT = "251e531"  # the code that played the final of 2026-12-27: 19 of 20 mazes, 10 of 10 blocked ways
FROZEN = ROOT / "docs" / "explore-results" / "frozen.json"
# app file -> (source file, names to take (None = all of it), imports)
PARTS = {
    "maze.py": ("explore/maze.py", None, ""),
    "memory.py": ("explore/maze_memory.py", None, ""),
    "hand.py": ("luanti_wood/player.py", ["DEG_PER_PX", "Hand"], "import math\nimport threading\nimport time\n"),
    "eyes.py": ("explore/maze_eyes.py", ["Eyes", "tensor"],
                "import numpy as np\nimport torch\nimport torch.nn.functional as F\nfrom torch import nn\n"),
    "legs.py": ("explore/maze_steer.py", ["CORRIDOR, TICK, SPEED", "FULL", "SIGHT", "LEAD", "Steer", "Walker"],
                "import time\n\nimport numpy as np\nimport torch\nfrom torch import nn\n\nfrom .eyes import Eyes, tensor\n"),
    "engine.py": ("explore/maze_play.py", ["TURN", "RIGHT", "CORRIDOR, SPEED, TO_WALL", "TRUST", "off_middle", "Explorer", "settled"],
                  "import math\nimport time\n\nimport numpy as np\n\nfrom .memory import BACK, STEP, Memory\n"),
}  # fmt: skip
SWAP = {
    "from player import Hand": "from .hand import Hand",
    "from maze_steer import Walker": "from .legs import Walker",
    "from maze_eyes import tensor": "from .eyes import tensor",
}


def source(path: str) -> str:
    return subprocess.run(
        ["git", "show", f"{COMMIT}:devtools/{path}"],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout.decode("utf-8")  # fmt: skip


def take(code: str, names) -> str:
    """The named top-level pieces, in the order they stand in the file."""
    if names is None:
        return code.split("from __future__ import annotations\n", 1)[1].lstrip("\n")
    out, lines = [], code.splitlines()
    for n in ast.parse(code).body:
        name = getattr(n, "name", None) or (ast.unparse(n.targets[0]).strip("()") if isinstance(n, ast.Assign) else None)  # fmt: skip
        if name in names:
            out.append("\n".join(lines[n.lineno - 1 : n.end_lineno]))
    if len(out) != len(names):
        raise SystemExit(f"found {len(out)} of {names}")
    return "\n\n\n".join(out) + "\n"


def build() -> dict:
    want = json.loads(FROZEN.read_text(encoding="utf-8"))["code"]
    files = {}
    for name, (path, names, imports) in PARTS.items():
        code = source(path)
        if path in want and hashlib.sha256(code.encode()).hexdigest() != want[path]:
            raise SystemExit(f"{path}: not the version that passed the final")
        body = take(code, names)
        for old, new in SWAP.items():
            body = body.replace(old, new)
        files[name] = (
            f'"""Tested explorer, part of the app. Do not edit: written by devtools/explore/to_app.py from {path}\n'
            f'at {COMMIT}, the version that passed its final (docs/explore-engine.md)."""\n\n'
            f"from __future__ import annotations\n\n{imports}\n{body}"
        )
    lua = source("explore/aimaze/init.lua")
    if hashlib.sha256(lua.encode()).hexdigest() != want["explore/aimaze/init.lua"]:
        raise SystemExit("aimaze: not the version that passed the final")
    files["maze_mod.py"] = (
        f'"""The small Luanti mod that builds the maze. Do not edit: written by devtools/explore/to_app.py at {COMMIT}."""\n\n'
        f"INIT_LUA = {json.dumps(lua, ensure_ascii=True)}  # noqa: E501\n"
    )
    return files


def tidy(files: dict, folder: Path):
    for name, text in files.items():
        (folder / name).write_text(text, encoding="utf-8", newline="\n")
    subprocess.run(["uvx", "ruff@0.15.0", "check", "-q", "--fix", "--select", "I,F401", *(str(folder / n) for n in files)], check=True)  # fmt: skip
    subprocess.run(["uvx", "ruff@0.15.0", "format", "-q", *(str(folder / n) for n in files)], check=True)  # fmt: skip


def main(argv=None) -> int:
    import tempfile

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    files = build()
    if not a.check:
        tidy(files, APP)
        print("wrote", ", ".join(files))
        return 0
    with tempfile.TemporaryDirectory(dir=ROOT / "src" / "bot_mmorpg" / "plugins") as tmp:  # fmt: skip
        tidy(files, Path(tmp))
        bad = [n for n in files if (Path(tmp) / n).read_bytes() != (APP / n).read_bytes()]  # fmt: skip
    print("changed by hand: " + ", ".join(bad) if bad else "the app has exactly the tested version")  # fmt: skip
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
