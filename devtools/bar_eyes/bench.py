"""Today's bar finder against the new one, on made-up frames and on real pictures of other games without any such bar. Rule and result: README.md.

python devtools/bar_eyes/bench.py 1 201 [--real <folder with pictures>] [--out result.json]     # with --out: once
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from multiprocessing import Pool
from pathlib import Path

import cv2

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "enemy_eyes")]
import bars  # noqa: E402
import frames  # noqa: E402
import healthbar  # noqa: E402

FINDERS = {"today": healthbar.find, "new": bars.find}


def hits(box, t) -> bool:
    """Good enough to know where the enemy is: the middle lies on the bar, and at least 40 % of the red that shows is in the box."""
    x0, y0, x1, y1 = box[0] * frames.W, box[1] * frames.H, box[2] * frames.W, box[3] * frames.H  # fmt: skip
    a, b, c, d = t["box"]
    both = min(x1, c) - max(x0, a)
    return a - 6 <= (x0 + x1) / 2 <= c + 6 and b - 6 <= (y0 + y1) / 2 <= d + 6 and both >= 0.4 * (c - a) and x1 - x0 <= 1.6 * (c - a)  # fmt: skip


def near_it(box, t) -> bool:
    x, y = (box[0] + box[2]) / 2 * frames.W, (box[1] + box[3]) / 2 * frames.H
    a, b, c, d = t["box"]
    return a - 60 <= x <= c + 60 and b - 8 <= y <= d + 8


def one(job) -> dict:
    kind, what, high = job
    if kind == "real":
        im, truth = cv2.resize(cv2.imread(what), (frames.W, frames.H)), []
    else:
        im, truth = frames.frame(what, None if kind == "bars" else 0)
    if high != frames.H:
        im = cv2.resize(im, (high * 16 // 9, high), interpolation=cv2.INTER_AREA)
    out = {"kind": kind, "what": str(what), "bars": truth}
    for name, find in FINDERS.items():
        t = time.perf_counter()
        boxes = find(im)
        ms = 1000 * (time.perf_counter() - t)
        out[name] = {"ms": round(ms, 1), "found": [any(hits(b, t) for b in boxes) for t in truth], "wrong": sum(not any(near_it(b, t) for t in truth) for b in boxes)}  # fmt: skip
    return out


GROUPS = {
    "far, free": lambda t: t["size"] == "far" and not t["covered"],
    "far, partly covered": lambda t: t["size"] == "far" and t["covered"],
    "near, free": lambda t: t["size"] == "near" and not t["covered"],
    "near, partly covered": lambda t: t["size"] == "near" and t["covered"],
}


def table(rows) -> dict:
    out: dict = {}
    for name in FINDERS:
        r = out[name] = {}
        for g, is_in in GROUPS.items():
            x = [f for row in rows for t, f in zip(row["bars"], row[name]["found"]) if t["size"] != "hidden" and is_in(t)]  # fmt: skip
            r[g] = [round(sum(x) / max(1, len(x)), 3), len(x)]
        for kind in ("bars", "empty", "real"):
            x = [row[name]["wrong"] > 0 for row in rows if row["kind"] == kind]
            r[f"pictures with a wrong bar, {kind}"] = [round(sum(x) / max(1, len(x)), 4), len(x)]  # fmt: skip
        ms = sorted(row[name]["ms"] for row in rows)
        r["ms, middle and 95 %"] = [ms[len(ms) // 2], ms[int(len(ms) * 0.95)]]
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("first", type=int)
    ap.add_argument("end", type=int)
    ap.add_argument("--real", nargs="*", default=[])
    ap.add_argument("--high", type=int, default=1080)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    if a.out and a.out.exists():
        raise SystemExit(f"{a.out} is already there: the test is played once")
    seeds = range(a.first, a.end)
    jobs = [("bars", s, a.high) for s in seeds] + [
        ("empty", s + 1_000_000, a.high) for s in seeds
    ]
    jobs += [
        ("real", str(f), a.high) for d in a.real for f in sorted(Path(d).glob("*.jpg"))
    ]
    cv2.setNumThreads(1)
    with Pool(4) as p:
        rows = p.map(one, jobs, chunksize=4)
    r = table(rows)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps({"numbers": r, "rows": rows}))
    for name, x in r.items():
        print(name)
        for k, v in x.items():
            print(f"   {k:36} {v}")
    print("wrong, new:", [row["what"] for row in rows if row["new"]["wrong"]][:12])


if __name__ == "__main__":
    main()
