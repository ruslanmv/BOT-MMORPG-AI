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
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows_pc"))
import gentle  # noqa: E402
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
                        "late": sorted(p.delays)[len(p.delays) // 2] if p.delays else 0,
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
    ap.add_argument("--one", type=int, default=None, help=argparse.SUPPRESS)
    a = ap.parse_args(argv)
    gentle.check_size(
        len(a.ports.split(",")),
        len(a.walkers.split(",")) * len(a.ports.split(",")) * a.bots,
    )
    gentle.begin("walking test")
    end = time.time() + a.minutes * 60
    if a.one is not None:
        rows: list = []
        bot_loop(a.walkers, int(a.ports), a.one, end, rows)
        print(json.dumps(rows), flush=True)
        return 0
    # one process per character: a slow walker must not make itself (or another one) late
    jobs = [
        (n, p, k)
        for n in a.walkers.split(",")
        for p in a.ports.split(",")
        for k in range(a.bots)
    ]
    base = [sys.executable, __file__, "--minutes", str(a.minutes)]
    ps = [subprocess.Popen([*base, "--walkers", n, "--ports", p, "--one", str(k)], stdout=subprocess.PIPE, text=True)
          for n, p, k in jobs]  # fmt: skip
    got: dict = {}
    for (n, _, _), p in zip(jobs, ps):
        text = p.communicate()[0].strip().splitlines()
        got.setdefault(n, []).extend(json.loads(text[-1]) if text else [])
    for n, rows in got.items():
        ok = [r for r in rows if r["ok"]]
        late = sorted(r["late"] for r in rows) or [0]
        print(json.dumps({"walker": n, "arrived": len(ok), "walks": len(rows), "share": round(len(ok) / max(1, len(rows)), 2),
                          "mean_s": round(sum(r["s"] for r in ok) / max(1, len(ok)), 1),
                          "late_ms": round(1000 * late[len(late) // 2])}), flush=True)  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
