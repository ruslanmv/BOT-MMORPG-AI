"""VPT's picture part lightly fine-tuned for Genshin wall eyes, checked over FOUR area splits (ChatGPT's review: one split is not
enough). Offline, GPU; nothing steers, nothing is approved.

    python devtools/learning_lab/vpt_finetune.py --data .dev-data/datasets/genshin-walk --runs .dev-data/game_sessions --vpt H:/botmmo/basalt \\
        --out .dev-data/learning-lab/vpt-finetune

Areas (teleported runs left out) are sorted and dealt into 4 folds; for fold k the test areas are fold k, the calibration areas fold k+1
(threshold at 6 % false alarms), the rest trains. Per fold, the same small head on:
  frozen_pretrained   VPT's picture part with OpenAI's training, frozen
  frozen_random       the same network with random weights, frozen
  tuned_pretrained    VPT's picture part with its last stack and dense layer trained a little on the training areas (3 epochs)
Reported per fold and as mean / min / max over the folds.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE),
    str(HERE.parents[0] / "outdoor_obstacles"),
    str(HERE.parents[0] / "windows_pc"),
]
import eyes_from_luanti as ef  # noqa: E402
import vpt_eyes as ve  # noqa: E402
import way_eyes as we  # noqa: E402


def folds(area_of: np.ndarray, k: int, n: int = 4):
    known = sorted({a for a in area_of})
    test = set(known[k::n])
    cal = set(known[(k + 1) % n :: n])
    te = np.array([a in test for a in area_of])
    ca = np.array([a in cal for a in area_of]) & ~te
    return ~te & ~ca, ca, te


def tune(net, X, y, idx, epochs: int = 3, seed: int = 0):
    """Train the last ImpalaCNN stack, the dense layer and a head together on the training pictures."""
    torch.manual_seed(seed)
    net = copy.deepcopy(net).cuda().train()
    for p in net.parameters():
        p.requires_grad = False
    proc = net.img_process
    train_parts = [proc.cnn.stacks[-1], proc.linear] + (
        [proc.cnn.dense] if hasattr(proc.cnn, "dense") else []
    )
    for part in train_parts:
        for p in part.parameters():
            p.requires_grad = True
    head = torch.nn.Sequential(
        torch.nn.Dropout(0.3),
        torch.nn.Linear(1024, 128),
        torch.nn.ReLU(),
        torch.nn.Linear(128, 1),
    ).cuda()
    params = [p for p in net.parameters() if p.requires_grad] + list(head.parameters())
    opt = torch.optim.AdamW(params, 1e-4, weight_decay=1e-4)
    pos = torch.tensor(
        max(1.0, float((y[idx] == 0).sum() / max(1, y[idx].sum()))), device="cuda"
    )
    for _ in range(epochs):
        for b in np.array_split(np.random.permutation(idx), max(1, len(idx) // 64)):
            x = (
                torch.nn.functional.interpolate(
                    X[b].float(), size=(128, 128), mode="area"
                )
                .permute(0, 2, 3, 1)[:, None]
                .cuda()
            )
            f = net.img_process(net.img_preprocess(x)).reshape(len(b), -1)
            loss = torch.nn.functional.binary_cross_entropy_with_logits(head(f)[:, 0], torch.tensor(y[b], dtype=torch.float32, device="cuda"), pos_weight=pos)  # fmt: skip
            opt.zero_grad()
            loss.backward()
            opt.step()
    net.eval()
    head.eval()
    with torch.no_grad():
        F = ve.features(net, X)
        return torch.sigmoid(head(torch.tensor(F, device="cuda"))[:, 0]).cpu().numpy()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--vpt", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--alarms", type=float, default=0.06)
    a = ap.parse_args(argv)
    sys.path[:0] = [str(a.vpt / d) for d in ("pydeps", "stubs", "code", "code/basalt")]
    import gentle

    gentle.begin("VPT fine-tuned for Genshin walls, four area splits")
    x, y, unseen, names, held, areas, calib, cal = ef.load(a.data, a.runs)
    area_of = np.array([areas[n] for n in names])
    X = ef.as_tensor(x)
    pre, rnd = ve.vpt_net(a.vpt, True), ve.vpt_net(a.vpt, False)
    F_pre, F_rnd = ve.features(pre, X), ve.features(rnd, X)
    report = {
        "pictures": int(len(y)),
        "stuck": int(y.sum()),
        "areas": len(set(area_of)),
        "folds": [],
    }
    for k in range(4):
        tr, ca, te = folds(area_of, k)
        row = {
            "fold": k,
            "test_pictures": int(te.sum()),
            "test_stuck": int(y[te].sum()),
        }
        for name, p in (("frozen_pretrained", ve.head(F_pre[tr], y[tr], F_pre)), ("frozen_random", ve.head(F_rnd[tr], y[tr], F_rnd)),
                        ("tuned_pretrained", tune(pre, X, y, np.where(tr)[0]))):  # fmt: skip
            limit = we.limit_for(p[ca], y[ca], a.alarms)
            r = we.numbers(p[te], y[te], limit)
            row[name] = {
                "found": r["not_open_found"],
                "false": r["open_called_not_open"],
                "auc": r["auc"],
            }
        report["folds"].append(row)
        print(json.dumps(row), flush=True)
    for name in ("frozen_pretrained", "frozen_random", "tuned_pretrained"):
        for m in ("found", "false", "auc"):
            v = [f[name][m] for f in report["folds"] if f[name][m] is not None]
            report[f"{name}_{m}"] = {
                "mean": round(float(np.mean(v)), 3),
                "min": round(float(min(v)), 3),
                "max": round(float(max(v)), 3),
            }
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "folds"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
