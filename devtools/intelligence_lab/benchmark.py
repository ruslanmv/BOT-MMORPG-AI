"""Lab-1 benchmark: re-measure every published model on its fixed fresh recording (development only).

Downloads the published weights (hash-checked, weights_only) and scores them on the fresh recording that was
never used for training: fresh macro-F1, accuracy, guessing baseline, and single-picture CPU latency
(p50 / p95 over --reps runs). Writes a private results file; nothing in production is touched.

    .venv/bin/python devtools/intelligence_lab/benchmark.py --out .dev-data/lab/benchmark-2026-12-21.json
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "devtools" / "sim_games"))
sys.path.insert(0, str(REPO / "src"))

# repo name | simulator key | fresh recording(s) in .dev-data/sims/runs (never trained on)
CHAMPIONS = [
    ("autoteach-supertuxkart-karts", "stk_karts", ["stkk-te-*"]),
    ("autoteach-flightgear-bank", "flightgear", ["fg-test"]),
    ("autoteach-gfootball-ball", "gfootball", ["gfb-test"]),
    ("autoteach-metadrive-traffic", "metadrive", ["md-verify"]),
    ("autoteach-flare-screens", "flare", ["flare-verify"]),
    ("autoteach-supertux-world", "supertux", ["stx-test"]),
    ("autoteach-openttd-climate", "openttd", ["ottd-test"]),
    ("autoteach-luanti-look", "luanti", ["mt-test"]),
    ("autoteach-endless-sky-screens", "endless_sky", ["es-test"]),
    ("autoteach-widelands-world", "widelands", ["wl-test"]),
    (
        "autoteach-crafter-facing",
        "crafter",
        ["fac-crafter-crafter-optimize-1212123504-test"],
    ),
    ("autoteach-vizdoom-monster", "vizdoom", ["fac-vizdoom-vizdoom-opt-1-test"]),
    ("autoteach-carracing-road", "carracing", ["cr-test"]),
    ("autoteach-nethack-neighbours", "nethack", ["fac-nethack-nethack-make-1-test"]),
    ("autoteach-kaz-danger", "kaz", ["fac-kaz-kaz-make-1-test"]),
    ("autoteach-miniworld-box", "miniworld", ["fac-miniworld-miniworld-make-1-test"]),
    ("autoteach-lunar-pad", "lunar", ["fac-lunar-lunar-make-1-test"]),
    ("autoteach-highway-lanes", "highway", ["hw-verify"]),
    ("autoteach-mujoco-pose", "mujoco", ["mujoco-test"]),
    ("autoteach-armagetron-phase", "armagetron", ["aa-test"]),
    ("autoteach-openarena-arena", "openarena", ["oa-test"]),
    ("autoteach-xonotic-arena", "xonotic", ["xon-test"]),
    ("autoteach-veloren-time", "veloren", ["vel-test"]),
]


def latency(bundle: Path, sim: str, run: list[Path], reps: int) -> dict:
    import torch
    from bot_mmorpg.plugins.ai_training import export as ex
    from PIL import Image
    from train_from_sim import load_rows

    model, man = ex.load_bundle(bundle)
    h, w = man["preprocessing"]["input_shape"][:2]
    _, rows = load_rows(sim, run, balanced=False)
    x = np.asarray(Image.open(rows[0]["path"]).convert("RGB").resize((w, h)), np.uint8)
    t = torch.from_numpy(x[None]).permute(0, 3, 1, 2).float().div(255)
    torch.set_num_threads(1)
    out = []
    with torch.no_grad():
        for _ in range(5):
            model(t)
        for _ in range(reps):
            t0 = time.perf_counter()
            model(t)
            out.append((time.perf_counter() - t0) * 1000)
    return {"p50_ms": round(float(np.percentile(out, 50)), 2), "p95_ms": round(float(np.percentile(out, 95)), 2),
            "threads": 1, "reps": reps}  # fmt: skip


def main(argv=None) -> int:
    from eval_model import evaluate
    from huggingface_hub import hf_hub_download

    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--out", required=True)
    p.add_argument("--reps", type=int, default=100)
    p.add_argument("--only", nargs="*")
    a = p.parse_args(argv)
    runs_dir = REPO / ".dev-data" / "sims" / "runs"
    results = []
    for name, sim, globs in CHAMPIONS:
        if a.only and name not in a.only:
            continue
        runs = sorted(q for g in globs for q in runs_dir.glob(g) if q.is_dir())
        row = {
            "repo": f"ruslanmv/{name}",
            "sim": sim,
            "fresh_runs": [r.name for r in runs],
        }
        if not runs:
            row["status"] = "skipped: fresh recording not on this machine"
            results.append(row)
            continue
        try:
            d = REPO / ".dev-data" / "sims" / "hf-downloads" / name
            for f in ("model.pth", "student_manifest.json"):
                hf_hub_download(row["repo"], f, local_dir=d)
            ev = evaluate(sim, d, runs)
            row.update({"status": "ok", "pictures": ev["pictures"], "accuracy": ev["accuracy"],
                        "fresh_macro_f1": ev["macro_f1"], "guess_macro_f1": ev["baseline_always_most_common"]["macro_f1"],
                        "weights_mb": ev["weights_mb"], **latency(d, sim, runs, a.reps)})  # fmt: skip
        except (
            Exception,
            SystemExit,
        ) as e:  # record and continue: one broken entry must not stop the suite
            row["status"] = f"error: {str(e)[:200]}"
        results.append(row)
        print(json.dumps(row), flush=True)
    out = {"schema": "lab-benchmark.v1", "measured_at": time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime()),
           "machine": "sandbox CPU, 1 torch thread for latency", "results": results}  # fmt: skip
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(out, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
