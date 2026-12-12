"""Score an exported AutoTeach model on a recorded test-world run (development only).

Use a run the model never trained on, e.g. a fresh recording with a new seed:

    .venv/bin/python devtools/sim_games/eval_model.py flare BUNDLE_DIR .dev-data/sims/runs/flare-verify

Prints accuracy, macro-F1, the per-label F1, the "always guess the most common
label" baseline, the mistakes and the speed per picture on this CPU.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "src"))

from train_from_sim import load_rows  # noqa: E402

from bot_mmorpg.plugins.ai_training import evaluation as ev  # noqa: E402
from bot_mmorpg.plugins.ai_training import export as ex  # noqa: E402


def evaluate(sim: str, bundle: Path, runs: list[Path]) -> dict:
    import torch

    model, man = ex.load_bundle(bundle)
    classes = man["label_schema"]["classes"]
    h, w = man["preprocessing"]["input_shape"][:2]
    data_classes, rows = load_rows(sim, runs, balanced=False)
    if data_classes != classes:
        raise SystemExit(f"model labels {classes} != recording labels {data_classes}")
    frames = np.stack(
        [
            np.asarray(Image.open(r["path"]).convert("RGB").resize((w, h)), np.uint8)
            for r in rows
        ]
    )
    y = np.array([classes.index(r["label"]) for r in rows])
    pred = ev.predict_classes(model, frames)
    f1 = ev.macro_f1(y, pred, len(classes))
    major = int(np.bincount(y, minlength=len(classes)).argmax())
    base = ev.macro_f1(y, np.full_like(y, major), len(classes))
    x = torch.from_numpy(frames[:1]).permute(0, 3, 1, 2).float().div(255)
    with torch.no_grad():
        for _ in range(3):
            model(x)
        t0 = time.perf_counter()
        for _ in range(30):
            model(x)
    ms = (time.perf_counter() - t0) / 30 * 1000
    mistakes = Counter(
        f"{classes[a]} -> {classes[b]}" for a, b in zip(y, pred) if a != b
    ).most_common(6)
    return {
        "model_id": man["model_id"],
        "pictures": int(len(y)),
        "per_class_count": {c: int((y == i).sum()) for i, c in enumerate(classes)},
        "correct": int((pred == y).sum()),
        "accuracy": round(float((pred == y).mean()), 4),
        "macro_f1": round(float(f1["macro_f1"]), 4),
        "per_class_f1": {classes[int(k)]: v for k, v in f1["per_class_f1"].items()},
        "baseline_always_most_common": {
            "label": classes[major],
            "accuracy": round(float(base["accuracy"]), 4),
            "macro_f1": round(float(base["macro_f1"]), 4),
        },
        "mistakes": mistakes,
        "ms_per_picture_cpu": round(ms, 2),
        "weights_mb": round((bundle / "model.pth").stat().st_size / 1e6, 2),
    }


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("sim", choices=["metadrive", "metadrive_steer", "flare", "highway"])
    p.add_argument("bundle")
    p.add_argument("runs", nargs="+")
    a = p.parse_args(argv)
    print(
        json.dumps(evaluate(a.sim, Path(a.bundle), [Path(r) for r in a.runs]), indent=2)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
