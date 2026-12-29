"""The one test of student 1 (STUDENT_1.md): ONE network, ONE look (way_eyes.py's own test looks twice, at the mirrored picture too).

    python devtools/nav_data/student_test.py WEIGHTS WALKS 67001-67024 docs/nav-data-results/student-1.json

Refuses when the result is already there."""

from __future__ import annotations

import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "outdoor_obstacles"))
import way_eyes as we  # noqa: E402


def verdict(n: dict, ms: float) -> dict:
    return {
        "not_open_found >= 0.70": n["not_open_found"] >= 0.70,
        "open_called_not_open <= 0.10": n["open_called_not_open"] <= 0.10,
        "better than always open": n["right"] > n["always_open_right"],
        "one look <= 10 ms": ms <= 10,
    }


def look_ms(model, x, looks: int = 200) -> float:
    """Middle of ``looks`` single looks with one thread."""
    before, took = torch.get_num_threads(), []
    torch.set_num_threads(1)
    with torch.no_grad():
        for i in range(looks):
            t = time.perf_counter()
            model(x[i % len(x)][None])
            took.append(1000 * (time.perf_counter() - t))
    torch.set_num_threads(before)
    return float(np.median(took))


def main() -> None:
    weights, walks, worlds, out = sys.argv[1:5]
    out = Path(out)
    if out.exists():
        raise SystemExit(f"{out} is already there: the test is played once")
    models, limit, blind = we.load(weights)
    if len(models) != 1:
        raise SystemExit("the student is one network")
    m = models[0]
    x, way, shut, rows = we.pictures(walks, worlds, m.wide)
    p, s = we.judge(m, x, way), shut.numpy()
    n, ms = we.numbers(p, s, limit), look_ms(m, x)
    rules = verdict(we.numbers(p, s, limit, digits=15), ms)
    world = np.array([Path(r["path"]).parent.name for r in rows])
    r = {"all": n, "ms_a_look": round(ms, 1), "limit": round(limit, 4), "rules": rules, "counts": n["not_open"] >= 150,
         "PASS": all(rules.values()) and n["not_open"] >= 150,
         "auc_without_the_picture": we.numbers(np.array(blind)[way.numpy()], s, 1.0)["auc"],
         "ways": we.split(p, s, limit, np.array([r["rel"] for r in rows])), "labels": we.split(p, s, limit, np.array([r["label"] for r in rows])),
         "worlds": we.split(p, s, limit, world), "weights_sha256": hashlib.sha256(Path(weights).read_bytes()).hexdigest()}  # fmt: skip
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=1))
    print(json.dumps({k: r[k] for k in list(r)[:7]}, indent=1))


if __name__ == "__main__":
    main()
