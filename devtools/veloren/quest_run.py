"""Play whole quests with one walker and write one honest result line per quest (docs/veloren-quest-task.md, dev only).

python devtools/veloren/quest_run.py --ports 14112 --walker learned --model .../walker.pt --per-world 5 --out R.jsonl
A lost connection, a crash or no reward in time is a row with won=false; nothing is dropped or repeated.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows_pc"))
import gentle  # noqa: E402
import quest_env as q  # noqa: E402
import quest_player as qp  # noqa: E402


def make_walker(a):
    if a.walker == "teacher":
        return qp.Teacher()
    if a.walker == "straight":
        return qp.StraightLine()
    import quest_net as qn

    return qn.Planner() if a.walker == "planner" else qn.load(a.model)


def one(port: int, n: int, a, lock) -> None:
    """One attempt: up to find_s to be given a quest (a new starting town when one has no work for us), then deliver."""
    row = {"port": port, "n": n, "walker": a.walker, "won": False}
    until, bot, q_, k = time.time() + a.find_s, None, None, 0
    try:
        while q_ is None and time.time() < until:
            if bot:
                bot.close()
            bot = q.Bot(
                port, f"{a.tag}{a.walker[:2]}{port % 1000}n{n}t{k}"[:18], town=n + k
            )
            k += 1
            p = qp.Player(bot, make_walker(a))
            if not qp.enter(p):
                row["entry_problem"] = str(bot.dead)
                continue
            t0 = time.time()  # nobody living here: a player would pick another town on the character screen
            while (
                time.time() - t0 < 12
                and len(qp.humans(p.obs, 120)) < 2
                and not bot.dead
            ):
                p.step()
            if len(qp.humans(p.obs, 120)) >= 2:
                q_ = qp.get_quest(p, a.max_m, min(until, time.time() + 200), a.min_m)
        row["towns_tried"] = k
        row["find_s"] = round(a.find_s - (until - time.time()))
        if q_ is None:
            row["error"] = f"no quest offered in {a.find_s:.0f} s"
        else:
            row.update(qp.finish_quest(p, q_))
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
    argv = list(sys.argv[1:] if argv is None else argv)
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ports", required=True)
    ap.add_argument(
        "--walker", choices=["learned", "teacher", "straight", "planner"], required=True
    )
    ap.add_argument("--model", default=None)
    ap.add_argument("--per-world", type=int, default=5)
    ap.add_argument("--max-m", type=float, default=1500)
    ap.add_argument("--min-m", type=float, default=80)
    ap.add_argument("--find-s", type=float, default=600)
    ap.add_argument("--tag", default="q")
    ap.add_argument("--keep-log", action="store_true")
    ap.add_argument("--only", type=int, default=None, help=argparse.SUPPRESS)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        import torch

        torch.set_num_threads(1)
    except ImportError:
        pass
    ports = [int(x) for x in a.ports.split(",")]
    gentle.check_size(len(ports), len(ports) * a.per_world if a.only is None else 1)
    gentle.begin("quests")
    if a.only is not None:
        one(ports[0], a.only, a, threading.Lock())
        return 0
    # one process per character: answers that queue up arrive late, and late answers look like bad walking
    t0, jobs = time.time(), []
    for n in range(1, a.per_world + 1):
        for port in ports:
            part = out.with_name(f"{out.stem}.{port}-{n}.part")
            cmd = [
                sys.executable,
                __file__,
                *argv,
                "--ports",
                str(port),
                "--only",
                str(n),
                "--out",
                str(part),
            ]
            jobs.append((port, n, part, subprocess.Popen(cmd)))
            time.sleep(0.5)
    rows = []
    for port, n, part, proc in jobs:
        code = proc.wait()
        if part.exists():
            rows.append(json.loads(part.read_text(encoding="utf-8")))
            part.unlink()
        else:  # a crashed player is a failed quest, never a missing one
            rows.append(
                {
                    "port": port,
                    "n": n,
                    "walker": a.walker,
                    "won": False,
                    "error": f"player process ended ({code})",
                }
            )
    with open(out, "a", encoding="utf-8") as f:
        f.writelines(json.dumps(r) + "\n" for r in rows)
    print(json.dumps({"walker": a.walker, "won": sum(r["won"] for r in rows), "quests": len(rows),
                      "minutes": round((time.time() - t0) / 60, 1)}))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
