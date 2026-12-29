"""Matched peak-RSS / wall-time comparison of AutoTeach training: eager vs compact batches (PR #194, dev only).

Each mode trains the SAME recorded runs with the SAME seed in its OWN fresh process (so peaks don't mix) through
devtools/sim_games/train_from_sim.py, which builds the dataset and runs AutoTeachManager offline. Reports the child's
peak RSS (ru_maxrss), wall time, gate verdict and held-out scores. Nothing is published or registered outside the
throwaway data roots.

    PYTHONPATH=src .venv/bin/python devtools/benchmark_autoteach_memory.py vizdoom RUN_TRAIN [RUN2 ...] --seed 7 \
        --out report.json [--repeats 1]
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import resource
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run_mode(sim: str, runs, seed: int, effort: str, compact: bool) -> dict:
    root = Path(tempfile.mkdtemp(prefix=f"atl-{'compact' if compact else 'eager'}-"))
    cmd = [sys.executable, str(HERE / "sim_games" / "train_from_sim.py"), sim, *runs, "--data-root", str(root),
           "--seed", str(seed), "--effort", effort, "--dataset-id", f"bench-{sim}"]  # fmt: skip
    if compact:
        cmd.append("--compact-batches")
    before = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    t0 = time.perf_counter()
    p = subprocess.run(cmd, capture_output=True, text=True, env=os.environ.copy())
    wall = time.perf_counter() - t0
    peak_kb = resource.getrusage(
        resource.RUSAGE_CHILDREN
    ).ru_maxrss  # max over children so far (Linux: KiB)
    try:
        out = json.loads(p.stdout[p.stdout.index("{") :])
    except ValueError:
        out = {"error": (p.stderr or p.stdout)[-600:]}
    tr = out.get("training", {})
    return {"mode": "compact" if compact else "eager", "exit": p.returncode, "wall_s": round(wall, 1),
            "peak_rss_mib": round(peak_kb / 1024, 1), "peak_note": "ru_maxrss of children (max so far; run eager first)" if before else "",
            "frames": out.get("dataset", {}).get("frames"), "state": tr.get("state"), "reason": tr.get("reason"),
            "test": tr.get("test"), "gate_verdict": (tr.get("gate") or {}).get("verdict") if isinstance(tr.get("gate"), dict) else tr.get("gate"),
            "error": out.get("error")}  # fmt: skip


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("sim")
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--effort", default="quick")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    res = []
    for compact in (
        False,
        True,
    ):  # each in its own process; the parent re-launches itself per mode
        if os.environ.get("_ATL_MODE") is None:
            env = dict(os.environ, _ATL_MODE="1" if compact else "0")
            p = subprocess.run([sys.executable, __file__, a.sim, *a.runs, "--seed", str(a.seed), "--effort", a.effort,
                                "--out", a.out + (".compact" if compact else ".eager")], env=env)  # fmt: skip
            res.append(
                json.loads(
                    Path(a.out + (".compact" if compact else ".eager")).read_text()
                )
                if p.returncode == 0
                else {"mode": compact, "error": "failed"}
            )
        elif os.environ["_ATL_MODE"] == ("1" if compact else "0"):
            r = run_mode(a.sim, a.runs, a.seed, a.effort, compact)
            Path(a.out).write_text(json.dumps(r, indent=1))
            return 0
    import torch

    report = {"environment": {"python": platform.python_version(), "torch": torch.__version__, "cpu_count": os.cpu_count(),
                              "threads": torch.get_num_threads(), "omp": os.environ.get("OMP_NUM_THREADS"), "machine": platform.machine()},
              "sim": a.sim, "runs": a.runs, "seed": a.seed, "effort": a.effort, "results": res}  # fmt: skip
    Path(a.out).write_text(json.dumps(report, indent=1))
    print(json.dumps(report, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
