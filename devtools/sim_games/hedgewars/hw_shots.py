"""Hedgewars bazooka shots (docs/hedgewars-bazooka-task.md), development only.

Hedgewars (GPL-2.0, apt) runs headless through ``hwengine --lua-test`` on a virtual screen. One
engine run = one random map (seed): shooter and target stay where the map put them, land is solid
and both hedgehogs are put back after every shot, so shots do not change the world. Each shell is
launched by the game's own physics (wind included); we log where it explodes.

    python3 hw_shots.py grid --maps Bamboo,Castle --seeds 1-3 --winds=-60,0,60 --out teach.jsonl
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENGINE = "/usr/lib/hedgewars/bin/hwengine"
DATA = "/usr/share/games/hedgewars/Data"
HIT_PX = 40
ANGLES = list(range(5, 180, 10))  # 18 angles, both directions
POWERS = [round(0.2 + 0.1 * k, 2) for k in range(9)]  # 0.2 .. 1.0
SHOT = re.compile(r"BOTMMO shot (\d+) (\d+) (-?\d+) (\d+) (-?\d+) (-?\d+) (-?\d+)")
TERR = re.compile(r"BOTMMO tr (\d+) (\d+) ([01]{24})(?![01])")
SCEN = re.compile(r"BOTMMO scen (\d+) (-?\d+) (-?\d+) (-?\d+) (-?\d+)")
MAPS = Path("/usr/share/games/hedgewars/Data/Maps")


def parse_seeds(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def theme_of(map_name: str) -> str:
    return (MAPS / map_name / "map.cfg").read_text().splitlines()[0].strip()


def run_shots(
    map_name: str, seed: int, nscen: int, shots: dict, timeout: int = 1800
) -> dict:
    """Fire ``shots[j]`` = [(angle_deg, power, wind)] for scenario j (1-based) on one map run."""
    lua = (HERE / "shots.lua.tmpl").read_text()
    table = "{" + ",".join("{" + ",".join(f"{{{a},{p},{w}}}" for a, p, w in shots.get(j, [])) + "}"
                           for j in range(1, nscen + 1)) + "}"  # fmt: skip
    for key, val in (("@SEED@", f"botmmo{seed}"), ("@MAP@", map_name), ("@THEME@", theme_of(map_name)),
                     ("@NSCEN@", str(nscen)), ("@SHOTS@", table)):  # fmt: skip
        lua = lua.replace(key, val)
    with tempfile.TemporaryDirectory(prefix="hw-") as tmp:
        script = Path(tmp) / "shots.lua"
        script.write_text(lua)
        env = dict(os.environ, HOME=tmp)
        try:
            proc = subprocess.run(["xvfb-run", "-a", "-s", "-screen 0 1024x768x24", ENGINE, "--prefix", DATA,
                                   "--user-prefix", str(Path(tmp) / "user"), "--nosound", "--nomusic",
                                   "--lua-test", str(script)],
                                  capture_output=True, text=True, errors="replace", timeout=timeout, env=env)  # fmt: skip
            log = proc.stdout + proc.stderr
        except (
            subprocess.TimeoutExpired
        ):  # a map run that hangs is skipped, never guessed
            return {
                "map": map_name,
                "seed": seed,
                "scenarios": [],
                "error": f"timed out after {timeout} s",
            }
    scen = {}
    for m in SCEN.finditer(log):
        n, sx, sy, tx, ty = map(int, m.groups())
        scen[n] = {"map": map_name, "seed": seed, "scen": n, "shooter": [sx, sy], "target": [tx, ty],
                   "dx": tx - sx, "dy": ty - sy, "shots": {}}  # fmt: skip
    rows = {}
    for m in TERR.finditer(log):
        rows.setdefault(int(m.group(1)), {})[int(m.group(2))] = m.group(3)
    for n_, rr in rows.items():
        if n_ in scen and len(rr) == 12:  # only a complete 24 x 12 picture counts
            scen[n_]["terrain"] = "".join(rr[r] for r in range(12))
    for m in SHOT.finditer(log):
        jj, kk, a, p, w, x, y = map(int, m.groups())
        sc = scen.get(jj)
        if sc is None:
            continue
        d = math.hypot(x - sc["target"][0], y - sc["target"][1])
        sc["shots"][kk] = {"angle": a, "power": p / 1000, "wind": w, "x": x, "y": y,
                           "dist": round(d, 1), "hit": d <= HIT_PX}  # fmt: skip
    out = []
    for n in sorted(scen):
        sc = scen[n]
        sc["shots"] = [sc["shots"][k] for k in sorted(sc["shots"])]
        out.append(sc)
    return {
        "map": map_name,
        "seed": seed,
        "scenarios": out,
        "error": None if scen else "no scenarios",
    }


def grid_shots(winds):
    return [(a, p, w) for w in winds for a in ANGLES for p in POWERS]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("grid")
    g.add_argument("--maps", required=True)
    g.add_argument("--seeds", default="1")
    g.add_argument("--scenarios", type=int, default=6)
    g.add_argument("--winds", default="-60,0,60")
    g.add_argument("--out", required=True)
    g.add_argument(
        "--terrain-only",
        action="store_true",
        help="place scenarios and draw terrain, fire nothing",
    )
    g.add_argument(
        "--timeout",
        type=int,
        default=300,
        help="seconds per map run (a normal run takes ~25 s)",
    )
    a = ap.parse_args()
    winds = [int(w) for w in a.winds.split(",")]
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out, "a") as f:
        for m in a.maps.split(","):
            for seed in parse_seeds(a.seeds):
                shots = (
                    {}
                    if a.terrain_only
                    else {j: grid_shots(winds) for j in range(1, a.scenarios + 1)}
                )
                r = run_shots(m, seed, a.scenarios, shots, timeout=a.timeout)
                for sc in r["scenarios"]:
                    f.write(json.dumps(sc) + "\n")
                f.flush()
                hits = [sum(x["hit"] for x in sc["shots"]) for sc in r["scenarios"]]
                print(
                    m,
                    seed,
                    r["error"] or f"scenarios={len(r['scenarios'])} hits={hits}",
                    flush=True,
                )


if __name__ == "__main__":
    main()
