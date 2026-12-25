"""Imitation data for the Commander (docs/sc2-commander-design.md, S0): teacher variants x training maps x races x
difficulties, several games at once (the Windows PC has 32 cores; the sandbox runs 1).

Training maps only: the final-test maps (EphemeronLE, WorldofSleepersLE, DiscoBloodbathLE, WintersGateLE) are refused.

    SC2PATH=... .dev-data/sims/venv-sc2/bin/python devtools/sc2/commander/gen_data.py --out DIR --seed 1000 \
        --difficulties Medium Hard --parallel 8
"""

from __future__ import annotations

import argparse
import itertools
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
TRAIN_MAPS = ("AcropolisLE", "ThunderbirdLE", "TritonLE")
FINAL_MAPS = ("EphemeronLE", "WorldofSleepersLE", "DiscoBloodbathLE", "WintersGateLE")
RACES = ("Terran", "Zerg", "Protoss")


def jobs(maps, difficulties, variants, seed: int) -> list:
    out = []
    for d, m, r, v in itertools.product(difficulties, maps, RACES, variants):
        out.append({"map": m, "race": r, "difficulty": d, "teacher": v, "seed": seed})
        seed += 1
    return out


def main(argv=None) -> int:
    import decisions as D  # noqa: F401  (checks the variants exist)

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--seed", type=int, default=1000)
    ap.add_argument("--difficulties", nargs="+", default=["Medium", "Hard"])
    ap.add_argument("--maps", nargs="+", default=list(TRAIN_MAPS))
    ap.add_argument("--variants", nargs="+", default=list(D.VARIANTS))
    ap.add_argument("--parallel", type=int, default=1)
    a = ap.parse_args(argv)
    sys.path.insert(0, str(HERE.parents[1] / "windows_pc"))
    import gentle

    a.parallel = gentle.on_owner_pc("StarCraft II games", a.parallel, 3)
    bad = [m for m in a.maps if m in FINAL_MAPS]
    if bad:
        raise SystemExit(f"final-test maps are never used for training: {bad}")

    def run(j):
        cmd = [sys.executable, str(HERE / "play.py"), "--map", j["map"], "--race", j["race"], "--difficulty",
               j["difficulty"], "--seed", str(j["seed"]), "--teacher", j["teacher"], "--out", a.out]  # fmt: skip
        r = subprocess.run(cmd, capture_output=True, text=True)
        line = next((x for x in r.stdout.splitlines() if x.startswith("{")), None)
        print(line or f'{{"error": "game failed", "job": {j!r}}}', flush=True)

    todo = jobs(a.maps, a.difficulties, a.variants, a.seed)
    with ThreadPoolExecutor(max_workers=max(1, a.parallel)) as pool:
        list(pool.map(run, todo))
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(HERE))
    raise SystemExit(main())
