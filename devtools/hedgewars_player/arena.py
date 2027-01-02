"""Play whole games of Hedgewars against the game's own players (development only, docs/hedgewars-player.md).

    python3 devtools/hedgewars_player/arena.py --seeds 1-8 --level 1 --mode simple --out games.jsonl
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE, DATA = "/usr/lib/hedgewars/bin/hwengine", "/usr/share/games/hedgewars/Data"
LINE = re.compile(rb"BOTMMO#(\d+)#([^#\n]*)#")
THEMES = ("Nature", "Island", "Desert", "Bamboo", "Castle", "Cave", "Snow", "Beach")


def check(b):
    n = 0
    for c in b:
        n = (n * 31 + c) % 999983
    return n


def lua(net):  # [[row, ...], ...] to a Lua table
    return "{" + ",".join(lua(x) if isinstance(x, (list, tuple)) else f"{x:.5g}" for x in net) + "}" if net else "{}"


def pace():  # the small helper that gives the game's own player its real time to think
    so = HERE.parents[1] / ".dev-data/hedgewars/pace.so"
    if not so.exists():
        so.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-o", str(so), str(HERE / "pace.c"), "-ldl"], check=True)
    return so


def game(seed, level=1, mode="simple", net=None, explore=0.0, hogs=4, walk=True, name="", display=None, timeout=600):
    """One whole game on the island that grows from ``seed``. Sides and the order of play change with the seed."""
    ours = seed % 2
    text = (HERE / "agent.lua").read_text()
    for k, v in {"OURS": ours, "MODE": mode, "EXPLORE": explore, "LEVEL": level, "HOGS": hogs, "WALK": str(walk).lower(), "NET": lua(net), "LUCK": seed * 7919 + 13,
                 "SEED": f"botmmo-{name}{seed}", "MAP": "", "THEME": THEMES[seed // 2 % len(THEMES)], "MAPGEN": "mgRandom"}.items():  # fmt: skip
        text = text.replace(f"@{k}@", str(v))
    with tempfile.TemporaryDirectory(prefix="hw-") as tmp:
        (Path(tmp) / "a.lua").write_text(text)
        cmd = [ENGINE, "--prefix", DATA, "--user-prefix", f"{tmp}/u", "--nosound", "--nomusic", "--stats-only", "--lua-test", f"{tmp}/a.lua"]
        try:
            p = subprocess.run(cmd, capture_output=True, timeout=timeout, env=dict(os.environ, HOME=tmp, LD_PRELOAD=str(pace())))
            raw = p.stdout + p.stderr
        except subprocess.TimeoutExpired as e:
            raw = e.stdout or b""
    lines = list(dict.fromkeys(m[2].decode() for m in LINE.finditer(raw) if check(m[2]) == int(m[1])))
    out = {"seed": seed, "name": name, "level": level, "mode": mode, "ours": ours, "result": "no result", "shots": []}
    for s in lines:
        w = s.split()
        if w[0] == "shot":
            out["shots"].append({"weapon": w[1], "aim": [int(w[2]), int(w[3])], "boom": [int(w[4]), int(w[5])], "hurt": int(w[6]),
                                 "own": int(w[7]), "gone": w[8], "value": float(w[9]), "f": [float(x) for x in w[10].split(",")]})  # fmt: skip
        elif w[0] == "result":
            out |= {"result": w[1], "turns": int(w[3]), "left": [int(x) for x in re.findall(r"-?\d+", s.split("ours")[-1])] if "ours" in s else []}
            out["opponent_thought_ms"] = out["left"].pop() if out["left"] else None
    if out["result"] == "no result":
        out["tail"] = raw[-600:].decode(errors="replace")
    return out


def seeds(text):
    return [n for part in text.split(",") for a, _, b in [part.partition("-")] for n in range(int(a), int(b or a) + 1)]


def play(todo, workers=2, **kw):
    with ThreadPoolExecutor(workers) as pool:
        yield from pool.map(lambda s: game(s, **kw), todo)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--seeds", required=True)
    a.add_argument("--level", type=int, default=1, help="the game's own player: 1 is the strongest, 5 the weakest")
    a.add_argument("--mode", default="simple", choices=("random", "simple", "net"))
    a.add_argument("--net", help="weights as JSON")
    a.add_argument("--explore", type=float, default=0.0)
    a.add_argument("--stay", action="store_true", help="never walk")
    a.add_argument("--workers", type=int, default=2)
    a.add_argument("--name", default="", help="family of islands: practice, check or final")
    a.add_argument("--out", required=True)
    o = a.parse_args()
    net = json.loads(Path(o.net).read_text()) if o.net else None
    done = []
    with open(o.out, "a") as f:
        for g in play(seeds(o.seeds), o.workers, level=o.level, mode=o.mode, net=net, explore=o.explore, walk=not o.stay, name=o.name):
            f.write(json.dumps(g) + "\n")
            f.flush()
            done.append(g["result"])
    print({k: done.count(k) for k in sorted(set(done))})
