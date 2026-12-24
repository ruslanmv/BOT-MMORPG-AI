"""Play whole quests with one walker and write one honest result line per quest (docs/veloren-quest-task.md, dev only).

python devtools/veloren/quest_run.py --ports 14112 --walker learned --model .../walker.pt --per-world 5 --out R.jsonl
A lost connection, a crash or no reward in time is a row with won=false; nothing is dropped or repeated.
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quest_env as q  # noqa: E402
import quest_player as qp  # noqa: E402


def make_walker(a):
    if a.walker == "teacher":
        return qp.Teacher()
    if a.walker == "straight":
        return qp.StraightLine()
    import quest_net as qn

    return qn.load(a.model)


def settle(port: int, name: str, first_town: int, until: float):
    """A new character in a starting town where somebody lives (a player picks the town on the character screen)."""
    bot = None
    for k in range(5):
        bot = q.Bot(port, f"{name}t{k}"[:18], town=first_town + k)
        t0 = time.time()
        while time.time() - t0 < 25 and time.time() < until and not bot.dead:
            o = bot.wait_obs(5)
            if o and len(qp.humans(o, 120)) >= 2:
                return bot, k + 1
        if k < 4 and time.time() < until:
            bot.close()
    return bot, 5


def one(port: int, n: int, a, lock) -> None:
    row = {"port": port, "n": n, "walker": a.walker, "won": False}
    t0, bot = time.time(), None
    try:
        bot, tried = settle(
            port, f"{a.tag}{a.walker[:2]}{port % 1000}n{n}", n, t0 + a.find_s
        )
        p = qp.Player(bot, make_walker(a))
        row.update(
            qp.run_quest(p, max_m=a.max_m, find_s=a.find_s - (time.time() - t0)),
            towns_tried=tried,
        )
        if a.keep_log:
            row["log"] = p.log[-60:]
    except Exception as e:  # noqa: BLE001 - a crash is a failed quest, never a missing one
        row.update(won=False, error=f"{type(e).__name__}: {e}")
    finally:
        if bot:
            bot.close()
    with lock, open(a.out, "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ports", required=True)
    ap.add_argument(
        "--walker", choices=["learned", "teacher", "straight"], required=True
    )
    ap.add_argument("--model", default=None)
    ap.add_argument("--per-world", type=int, default=5)
    ap.add_argument("--max-m", type=float, default=1500)
    ap.add_argument("--find-s", type=float, default=600)
    ap.add_argument("--tag", default="q")
    ap.add_argument("--keep-log", action="store_true")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    try:
        import torch

        torch.set_num_threads(1)
    except ImportError:
        pass
    lock, ts, t0 = threading.Lock(), [], time.time()
    for n in range(1, a.per_world + 1):
        for port in (int(x) for x in a.ports.split(",")):
            ts.append(threading.Thread(target=one, args=(port, n, a, lock)))
            ts[-1].start()
            time.sleep(0.5)
    for t in ts:
        t.join()
    rows = [
        json.loads(x)
        for x in Path(a.out).read_text(encoding="utf-8").splitlines()
        if x.strip()
    ]
    print(json.dumps({"walker": a.walker, "won": sum(r["won"] for r in rows), "quests": len(rows),
                      "minutes": round((time.time() - t0) / 60, 1)}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
