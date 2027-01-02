"""Compare settings on a fixed set of practice levels, one change at a time.

python bench.py DATA PLAYER OUT "name=options" ...   (options: e.g. --numbers 6,1.2,.25,6,.7,.3,3 --horizon 150 --tries 60 --seed 1)
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from practice import play

LEVELS = """medium/spiralup medium/cross medium/spiraldn medium/title hard/grid hard/hump hard/rampup hard/quads hard/poker hard/check easy/curved easy/mover
mym/drive1 mym/earthquake mym/up mym/descent mym/drive2 mym2/sonic mym2/push mym2/translation mym2/speed tones/canals tones/hurdles tones/swoop""".split()


def main():
    data, player, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    specs = []
    for spec in sys.argv[4:]:
        name, _, options = spec.partition("=")
        more, seed = options.split(), 1
        if "--seed" in more:
            i = more.index("--seed")
            seed = int(more[i + 1])
            del more[i : i + 2]
        specs.append((name, seed, more))
    with ThreadPoolExecutor(4) as ex:
        jobs = [(name, [ex.submit(play, data, player, x, seed, more) for x in LEVELS]) for name, seed, more in specs]
        for name, futures in jobs:
            rows = [f.result() for f in futures]
            part = sum(1 if r["done"] else min(1, r.get("coins", 0) / max(1, r.get("need", 1))) * 0.5 for r in rows)
            line = {"name": name, "done": sum(r["done"] for r in rows), "part": round(part, 2), "won_s": round(sum(r["seconds"] for r in rows if r["done"]), 1)}
            line["not"] = [f"{r['level']}:{r['why']}:{r.get('coins')}/{r.get('need')}" for r in rows if not r["done"]]
            with out.open("a") as f:
                f.write(json.dumps(line) + "\n")


main()
