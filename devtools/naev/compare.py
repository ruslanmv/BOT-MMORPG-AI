"""The learned pilot, our pilot without practice and the game's own pilot on the same duels (docs/naev-task.md).

python devtools/naev/compare.py --net .dev-data/naev/p1/net.json --seeds 8001-8040 --out docs/naev-results/choose.jsonl
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import arena  # noqa: E402

LIMIT = 90  # seconds of game time, as in the rule


def duel(seed: int, who: str, enemy: str) -> dict:
    ours = enemy if who == "stock" else "duelist"
    d = arena.duel(seed, *((ours, enemy) if seed % 2 else (enemy, ours)))
    return {**d, "w": 1} if who == "learned" else d


def result(r: dict) -> str:
    us, them = ("a", "b") if r["seed"] % 2 else ("b", "a")
    if r[us + "_won"]:
        return "won"
    if r[them + "_won"]:
        return "lost"
    return "both down" if r["a_left"] == 0 else "nobody down"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--net", required=True)
    ap.add_argument("--seeds", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--enemy", default="empire_norun")
    ap.add_argument("--who", default="learned,untrained,stock")
    ap.add_argument("--display", type=int, default=70)
    a = ap.parse_args()
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} exists: a finished comparison is not run again")
    net = json.loads(Path(a.net).read_text())["w"]
    lo, hi = (int(x) for x in a.seeds.split("-"))
    who = a.who.split(",")

    def play(k):
        duels = [duel(s, who[k], a.enemy) for s in range(lo, hi + 1)]
        rows = arena.run(duels, f":{a.display + k}", LIMIT, 1500, load="vulcan", weights=[net], speed=6, fps=1000)  # fmt: skip
        return [{"who": who[k], "result": result(r), **r} for r in rows]

    with ThreadPoolExecutor(len(who)) as ex:
        rows = [r for part in ex.map(play, range(len(who))) for r in part]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    for w in who:
        mine = [r["result"] for r in rows if r["who"] == w]
        print(w, len(mine), {x: mine.count(x) for x in ("won", "lost", "both down", "nobody down")})  # fmt: skip
    print("network", hashlib.sha256(json.dumps(net).encode()).hexdigest()[:16])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
