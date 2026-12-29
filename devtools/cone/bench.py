"""How well the camera direction is read from the small map, and what a wrong one costs. The explorer itself in the pretend land of patchy.py.

python devtools/cone/bench.py today,ground 1 9 [OUT.jsonl] [--patch 0.2] [--cone 1.25] [--shine 6]     # with OUT: once
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import types
from pathlib import Path
from unittest import mock

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "outdoor_map"), str(HERE.parent / "pc_control")]  # fmt: skip
import drive_explore  # noqa: E402
import ground  # noqa: E402
import patchy  # noqa: E402

FULL = np.full((10, 200, 3), (60, 230, 150), np.uint8)
SECONDS = 180


def off(a, b) -> float:
    return abs((a - b + 180) % 360 - 180)


def one(job) -> dict:
    name, seed, patch, cone, shine = job
    w = patchy.Patchy(seed, patch, cone, shine)
    d, rows, g, made = drive_explore, [], ground.Ground(), []
    real, plain = d.memory.View, d.ex.heading_scores

    class Spy(real):
        def __init__(self):
            super().__init__()
            made.append(self)

        def see(self, scores):
            before = self.jumps
            out = super().see(scores)
            rows.append((off(int(np.argmax(scores)) * 3, w.cam), off(out, w.cam), self.jumps > before))  # fmt: skip
            return out

    def scores(crop):
        if name == "today":
            return plain(crop)
        # the bench knows the place exactly; the explorer's own is one or two tenths of a second old
        return g.scores(crop, w.pos - w.start, made[-1].cam if made else None)

    cal = types.SimpleNamespace(crop=w.crop, boxes=lambda _f: {"health": FULL}, layout=None)  # fmt: skip
    with tempfile.TemporaryDirectory() as out, mock.patch.object(d.memory, "View", Spy), mock.patch.object(d.ex, "heading_scores", scores):  # fmt: skip
        a = types.SimpleNamespace(memory=None, seconds=SECONDS, out=Path(out))
        s = d.run(a, cal, w.send, patchy.pretend.Stream(w, 0.15), clock=lambda: w.t, sleep=lambda x: setattr(w, "t", w.t + x))  # fmt: skip
    r = np.array(rows, float)
    walked = w.ahead_s + w.side_s
    return {"way": name, "world": seed, "minutes": round(w.t / 60, 2), "squares": s.get("new_squares_this_run"), "looks": len(r),
            "raw_wrong": round(float((r[:, 0] > 30).mean()), 3), "used_wrong": round(float((r[:, 1] > 30).mean()), 3), "jumps": int(r[:, 2].sum()),
            "jumps_raw_right": int(((r[:, 0] <= 30) & (r[:, 2] > 0)).sum()), "sideways": round(w.side_s / max(walked, 0.1), 3),
            "sideways_as_reported": (s.get("camera") or {}).get("looks_sideways"), "standing": round(1 - walked / w.t, 3), "stopped": s.get("stopped")}  # fmt: skip


def table(rows) -> dict:
    out = {}
    for name in dict.fromkeys(r["way"] for r in rows):
        x = [r for r in rows if r["way"] == name]
        m = sum(r["minutes"] for r in x)

        def mean(k, x=x, m=m):
            return round(sum(r[k] * r["minutes"] for r in x) / m, 3)

        out[name] = {"worlds": len(x), "squares_a_minute": round(sum(r["squares"] or 0 for r in x) / m, 2), "squares_a_world": round(sum(r["squares"] or 0 for r in x) / len(x), 1),
                     "jumps_in_5_minutes": round(5 * sum(r["jumps"] for r in x) / m), "of_these_raw_was_right": round(sum(r["jumps_raw_right"] for r in x) / max(1, sum(r["jumps"] for r in x)), 2),
                     **{k: mean(k) for k in ("raw_wrong", "used_wrong", "sideways", "sideways_as_reported", "standing")}, "early_ends": [r["stopped"][:60] for r in x if r["minutes"] < SECONDS / 60 - 0.2]}  # fmt: skip
    return out


def main() -> None:
    from multiprocessing import Pool

    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("ways")
    ap.add_argument("first", type=int)
    ap.add_argument("end", type=int)
    ap.add_argument("out", nargs="?", type=Path)
    ap.add_argument("--patch", type=float, default=0.2)
    ap.add_argument("--cone", type=float, default=1.25)
    ap.add_argument("--shine", type=float, default=6.0)
    a = ap.parse_args()
    if a.out and a.out.exists():
        raise SystemExit(f"{a.out} is already there: the test is played once")
    jobs = [(n, s, a.patch, a.cone, a.shine) for s in range(a.first, a.end) for n in a.ways.split(",")]  # fmt: skip
    rows = []
    with Pool(4) as p:
        for r in p.imap_unordered(one, jobs):
            rows.append(r)
            if a.out:
                print(json.dumps(r), flush=True)
    rows.sort(key=lambda r: (r["world"], r["way"]))
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text("".join(json.dumps(r) + "\n" for r in rows))
    for k, v in table(rows).items():
        print(k, json.dumps(v))


if __name__ == "__main__":
    main()
