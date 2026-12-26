"""Walk many characters to random places in our practice worlds and record what the teacher would do (dev only).

The teacher (the villagers' own path finder) labels EVERY step. Who drives is mixed: `--beta` is the share of walks the
teacher drives itself; in the rest the current network drives and the teacher only corrects it (DAgger), so the data
contains the network's own mistakes and the way out of them.

python devtools/veloren/quest_collect.py --ports 14100,14101 --bots 10 --minutes 20 --beta 1.0 --out E:/.../r0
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

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "windows_pc"))
import gentle  # noqa: E402
import quest_env as q  # noqa: E402
import quest_net as qn  # noqa: E402
import quest_player as qp  # noqa: E402


def worker(k: int, port: int, a, end: float, stats: list, lock) -> None:
    rnd = random.Random(a.seed * 1000 + k)
    rows = {k: [] for k in "hwsdjvr"}
    n_file, walks = 0, 0

    def flush():
        nonlocal n_file
        if rows["d"]:
            np.savez_compressed(Path(a.out) / f"b{k:03d}-{n_file:03d}.npz", h=np.stack(rows["h"]), w=np.stack(rows["w"]),
                                s=np.stack(rows["s"]), d=np.array(rows["d"], np.int8), r=np.stack(rows["r"]), v=np.array(rows["v"], np.uint8), j=np.array(rows["j"], np.uint8),
                                port=port)  # fmt: skip
            n_file += 1
            for v in rows.values():
                v.clear()

    while time.time() < end:
        bot = q.Bot(port, f"c{a.seed}x{k}x{walks}"[:18], town=rnd.randrange(5))
        try:
            student = qn.load(a.model) if a.model else None
            teacher = qp.Teacher()
            feat = student or qn.Learned(qn.make_net())
            p = qp.Player(bot, teacher)
            t0 = time.time()
            while p.step() is None and time.time() - t0 < 90 and not bot.dead:
                pass
            if not p.obs:
                time.sleep(5)
                continue
            for _ in range(12):  # a new character (new starting village) every 12 walks
                if time.time() > end or bot.dead:
                    break
                drives = (
                    teacher if student is None or rnd.random() < a.beta else student
                )
                feat.reset()

                class Mixed:
                    kind = "mixed"
                    rescue = 0

                    def act(self, o, goal):
                        f = feat.features(o, goal)
                        t = teacher.act(o, goal)
                        if (
                            o.get("teacher") or o["water"]
                        ):  # swimming: the path finder is silent, straight on is right
                            for key, v in zip("hws", f):
                                rows[key].append(v)
                            rows["d"].append(qn.direction_class(t[0], t[1]))
                            rows["j"].append(int(t[2]))
                            r = np.full(
                                (24, 3), 127, np.int8
                            )  # the teacher's route, relative to the character's block
                            here = [
                                math.floor(o["pos"][0]),
                                math.floor(o["pos"][1]),
                                round(o["pos"][2]),
                            ]
                            for i, n in enumerate(o.get("route") or []):
                                r[i] = np.clip(np.subtract(n, here), -120, 120)
                            rows["r"].append(r)
                            rows["v"].append(int(0.1 < math.hypot(t[0], t[1]) < 0.75))
                        act = t
                        if drives is student and student is not None:
                            # stuck for 6 s: the teacher shows the way out for 5 s, so we do not record one spot forever
                            if feat.stuck > 30 and self.rescue <= 0:
                                self.rescue = 25
                                rescues[0] += 1
                            self.rescue -= 1
                            if self.rescue <= 0:
                                act = feat.decide(f)
                        elif (
                            rnd.random() < 0.06
                        ):  # small stumbles, so the teacher also shows how to recover
                            r = rnd.uniform(0, 2 * math.pi)
                            act = (math.cos(r), math.sin(r), rnd.random() < 0.3)
                        feat.last = (act[0], act[1], float(act[2]))
                        return act

                rescues = [0]
                p.walker = Mixed()
                x, y, _ = p.obs["pos"]
                people = [
                    s for s in qp.humans(p.obs, 120) if math.hypot(*s["d"][:2]) > 12
                ]
                t1, r = time.time(), rnd.uniform(60, 400)
                if (
                    people and rnd.random() < 0.6
                ):  # the job itself: walk up to a villager, wherever they stand
                    who = rnd.choice(people)
                    r, what = math.hypot(*who["d"][:2]), "person"
                    ok = p.walk(
                        qp.person(who["u"]), min(end, t1 + 45 + r / 2.0), near=4.0
                    )
                    left = next(
                        (
                            math.hypot(*s["d"])
                            for s in p.obs["seen"]
                            if s["u"] == who["u"]
                        ),
                        999.0,
                    )
                else:
                    ang, what = rnd.uniform(0, 2 * math.pi), "place"
                    goal = (x + r * math.cos(ang), y + r * math.sin(ang))
                    ok = p.walk(goal, min(end, t1 + 40 + r / 2.0), near=8)
                    left = math.dist(p.obs["pos"][:2], goal)
                walks += 1
                with lock:
                    stats.append({"driver": drives.kind, "ok": bool(ok), "rescues": rescues[0], "delay_ms": round(1000 * float(np.percentile(p.delays or [0], 90))), "m": round(r), "s": round(time.time() - t1, 1),
                                  "left": round(left), "goal": what})  # fmt: skip
                if len(rows["d"]) > 4000:
                    flush()
        finally:
            bot.close()
    flush()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--ports", required=True)
    ap.add_argument("--bots", type=int, default=3, help="characters per world")
    ap.add_argument("--minutes", type=float, default=20)
    ap.add_argument("--beta", type=float, default=1.0)
    ap.add_argument("--model", default=None)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--first", type=int, default=0, help=argparse.SUPPRESS)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    ports = [int(x) for x in a.ports.split(",")]
    gentle.check_size(len(ports), len(ports) * a.bots)
    gentle.begin("recording")
    if len(ports) > 1 or a.bots > 2:
        # one process per world: 30 characters in one Python process answered so late that the teacher itself was stuck
        # 42 % of the time, against 5 % when it could keep up (2026-12-25)
        # and at most two characters per process: the network needs ~10 ms per decision and they would queue up
        for old in out.glob("walks-*.json"):
            old.unlink()
        base = [sys.executable, __file__, "--minutes", str(a.minutes), "--beta", str(a.beta), "--seed", str(a.seed),
                "--out", a.out, *(["--model", a.model] if a.model else [])]  # fmt: skip
        ps = [
            subprocess.Popen(
                [
                    *base,
                    "--ports",
                    str(p),
                    "--first",
                    str(i * a.bots + b),
                    "--bots",
                    str(min(2, a.bots - b)),
                ]
            )
            for i, p in enumerate(ports)
            for b in range(0, a.bots, 2)
        ]
        codes = [p.wait() for p in ps]
        stats = [
            s
            for f in sorted(out.glob("walks-*.json"))
            for s in json.loads(f.read_text(encoding="utf-8"))
        ]
        (out / "walks.json").write_text(json.dumps(stats), encoding="utf-8")
        res = {}
        for kind in sorted({s["driver"] for s in stats}):
            g = [s for s in stats if s["driver"] == kind]
            ok = [s for s in g if s["ok"]]
            res[kind] = {
                "walks": len(g),
                "arrived": len(ok),
                "without_rescue": sum(not s["rescues"] for s in ok),
            }
        late = sorted(s["delay_ms"] for s in stats)
        n = sum(len(np.load(f)["d"]) for f in out.glob("*.npz"))
        print(
            json.dumps(
                {
                    "steps": n,
                    "walks": res,
                    "delay_ms_median_max": [late[len(late) // 2], late[-1]],
                    "exit": codes,
                }
            )
        )
        return max(codes)
    try:
        import torch

        torch.set_num_threads(1)
    except ImportError:
        pass
    stats, lock, end, ts = [], threading.Lock(), time.time() + a.minutes * 60, []
    for b in range(a.bots):
        ts.append(
            threading.Thread(
                target=worker, args=(a.first + b, ports[0], a, end, stats, lock)
            )
        )
        ts[-1].start()
        time.sleep(0.4)
    for t in ts:
        t.join()
    (out / f"walks-{a.first:03d}.json").write_text(json.dumps(stats), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
