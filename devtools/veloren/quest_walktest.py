"""Quick, fair comparison of walkers: walk up to villagers at least 40 m away, alone, no teacher help (dev only).

python devtools/veloren/quest_walktest.py --ports 14112,14120 --minutes 2 --walkers teacher,planner,straight,learned:PATH
Every walker gets the same number of characters, the same starting towns and the same time per walk, at the same time.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quest_env as q  # noqa: E402
import quest_net as qn  # noqa: E402
import quest_player as qp  # noqa: E402


def make(name: str):
    if name == "teacher":
        return qp.Teacher()
    if name == "straight":
        return qp.StraightLine()
    if name == "planner":
        return qn.Planner()
    return qn.load(name.split(":", 1)[1])


def bot_loop(name: str, port: int, k: int, end: float, rows: list) -> None:
    rnd, n = random.Random(1000 * port + k), 0
    while time.time() < end - 15:
        bot = q.Bot(
            port, f"w{name[:2]}{k}n{n}{int(time.time()) % 1000}"[:18], town=k + n
        )
        n += 1
        try:
            w = make(name)
            p = qp.Player(bot, w)
            if not qp.enter(p, 30):
                continue
            t0 = time.time()
            while time.time() - t0 < 6 and len(qp.humans(p.obs, 120)) < 3:
                p.step()
            for _ in range(4):
                far = [
                    s for s in qp.humans(p.obs, 120) if math.hypot(*s["d"][:2]) >= 40
                ]
                if not far or time.time() > end - 5:
                    break
                s = rnd.choice(far)
                if hasattr(w, "reset"):
                    w.reset()
                t1, limit = time.time(), 60.0
                ok = p.walk(qp.person(s["u"]), min(end + 40, t1 + limit), near=4.0)
                rows.append(
                    {
                        "ok": ok,
                        "s": time.time() - t1,
                        "m": math.hypot(*s["d"][:2]),
                        "port": port,
                    }
                )
        finally:
            bot.close()


def main(argv=None) -> int:
    import torch

    torch.set_num_threads(1)
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ports", required=True)
    ap.add_argument("--walkers", required=True)
    ap.add_argument(
        "--bots", type=int, default=3, help="characters per walker and world"
    )
    ap.add_argument("--minutes", type=float, default=2)
    a = ap.parse_args(argv)
    names = a.walkers.split(",")
    if len(names) > 1:  # one process per walker, so none of them waits for another
        base = [
            sys.executable,
            __file__,
            "--ports",
            a.ports,
            "--bots",
            str(a.bots),
            "--minutes",
            str(a.minutes),
        ]
        for p in [subprocess.Popen([*base, "--walkers", n]) for n in names]:
            p.wait()
        return 0
    end, rows, ts = time.time() + a.minutes * 60, [], []
    for port in (int(x) for x in a.ports.split(",")):
        for k in range(a.bots):
            ts.append(
                threading.Thread(target=bot_loop, args=(names[0], port, k, end, rows))
            )
            ts[-1].start()
    for t in ts:
        t.join()
    ok = [r for r in rows if r["ok"]]
    print(json.dumps({"walker": names[0], "arrived": len(ok), "walks": len(rows), "share": round(len(ok) / max(1, len(rows)), 2),
                      "mean_s": round(sum(r["s"] for r in ok) / max(1, len(ok)), 1)}), flush=True)  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
