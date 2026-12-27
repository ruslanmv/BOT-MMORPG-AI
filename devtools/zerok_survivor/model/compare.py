"""Do the split bot (script chooser) and the original bot give exactly the same orders? Plays both in a pretend world (pretend.lua).

pip install lupa; python devtools/zerok_survivor/model/compare.py [--games 20] [--minutes 30]
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from lupa.lua51 import LuaRuntime

HERE = Path(__file__).resolve().parent
NUMBERS = json.loads((HERE.parent / "results" / "hunters.json").read_text())


def run(file: Path, seed: int, minutes: float, **more) -> tuple[str, dict]:
    src = file.read_text()
    a, b = src.index("local P = {"), src.index("--@NUMBERS@")
    p = (
        dict(re.findall(r"(\w+) = ([\d.]+)", src[a:b]))
        | {k: v for k, v in NUMBERS.items()}
        | more
    )
    p["minutes"] = minutes
    src = (
        src[:a]
        + "local P = { "
        + ", ".join(f"{k} = {v}" for k, v in p.items())
        + " } "
        + src[b:]
    )
    lua = LuaRuntime()
    g = lua.globals()
    g.SEED, g.MINUTES = seed, minutes
    lua.execute((HERE / "pretend.lua").read_text())
    lua.execute(src)
    _, orders = lua.eval("RUN()")
    said = lua.eval("CHOICES or ''")
    return str(orders), {
        k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", said) if k != "choose"
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--minutes", type=float, default=30)
    a = ap.parse_args()
    same, orders, script, rnd = 0, 0, Counter(), Counter()
    for seed in range(1, a.games + 1):
        old, _ = run(HERE.parent / "survivor.lua", seed, a.minutes)
        new, c = run(HERE / "survivor.lua", seed, a.minutes, choose=0)
        _, r = run(HERE / "survivor.lua", seed, a.minutes, choose=1, rseed=seed)
        same += old == new
        orders += old.count("\n") + 1
        script.update(c)
        rnd.update(r)
        if old != new:
            for i, (x, y) in enumerate(zip(old.split("\n"), new.split("\n"))):
                if x != y:
                    print("seed", seed, "first difference at order", i, "|", x, "|", y)
                    break
    print(
        json.dumps(
            {
                "games": a.games,
                "same": same,
                "orders": orders,
                "script_choices": script,
                "random_choices": rnd,
            }
        )
    )


if __name__ == "__main__":
    main()
