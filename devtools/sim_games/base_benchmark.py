"""Smart Base B0: does a genre base make a new game learn better? (development only)

Builds a base ("eyes" only) from several free games with one shared MobileNetV3-Small
and one answer slice per game, then trains a target game it never saw twice with
the same loop, pictures and seeds: once from zero, once from the base. Both are
scored on the target's fresh recording (other tracks / worlds). Nothing here touches
AutoTeach, ModelHub or the store.

    .venv/bin/python devtools/sim_games/base_benchmark.py \\
        --sources metadrive=md-labels,md-traffic2 carracing=cr-train highway=hw-train \\
        --target stk_karts --target-train 'stkk-tr-*' --target-test 'stkk-te-*' \\
        --out .dev-data/sims/smartbase/b0-racing

Results go to OUT/results.json: per data fraction and seed, fresh macro-F1 and
accuracy for both arms, plus the mean difference. The conclusion may be "the base
does not help"; that is a valid result.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "src"))
RUNS = REPO / ".dev-data" / "sims" / "runs"

from train_from_sim import load_rows  # noqa: E402

SIZE = (224, 126)  # one input size for every game in a base (width, height)
ARCH = "mobilenet_v3"


def runs_of(spec: str) -> list[Path]:
    out: list[Path] = []
    for part in spec.split(","):
        out += (
            sorted(RUNS.glob(part)) if any(c in part for c in "*?[") else [RUNS / part]
        )
    missing = [p for p in out if not (p / "truth.jsonl").exists()]
    if missing or not out:
        raise SystemExit(f"no recording for {spec!r}: {missing}")
    return out


def load_task(sim: str, runs: list[Path], cap: int, balanced: bool, seed: int):
    classes, rows = load_rows(sim, runs, balanced=balanced)
    rows = [r for r in rows if r.get("label") in classes]
    if cap and len(rows) > cap:
        rows = random.Random(seed).sample(rows, cap)
    x = np.stack(
        [
            np.asarray(Image.open(r["path"]).convert("RGB").resize(SIZE), np.uint8)
            for r in rows
        ]
    )
    y = np.array([classes.index(r["label"]) for r in rows], np.int64)
    return classes, x, y


def fraction(x, y, frac: float, seed: int):
    """The same class mix, fewer pictures (stratified)."""
    if frac >= 1.0:
        return x, y
    rng = np.random.default_rng(seed)
    keep = []
    for c in np.unique(y):
        idx = np.flatnonzero(y == c)
        keep += list(rng.choice(idx, max(4, int(len(idx) * frac)), replace=False))
    keep = np.array(sorted(keep))
    return x[keep], y[keep]


def build(n_out: int):
    from bot_mmorpg.scripts.models_pytorch import get_model

    return get_model(ARCH, num_actions=n_out, pretrained=False)


def to_tensor(xb):
    import torch

    return torch.from_numpy(xb).permute(0, 3, 1, 2).float().div(255)


def pretrain_base(tasks: dict, epochs: int, seed: int, batch: int = 48) -> dict:
    """One backbone, one answer slice per game; every batch round mixes the games."""
    import torch

    torch.manual_seed(seed)
    offsets, n = {}, 0
    for name, (classes, _, _) in tasks.items():
        offsets[name] = (n, n + len(classes))
        n += len(classes)
    model = build(n)
    opt = torch.optim.AdamW(model.parameters(), lr=1e-3, weight_decay=1e-4)
    rng = np.random.default_rng(seed)
    steps = max(len(t[1]) for t in tasks.values()) // batch
    log = []
    for ep in range(epochs):
        model.train()
        total = 0.0
        for _ in range(steps):
            opt.zero_grad()
            loss = 0.0
            for name, (_, x, y) in tasks.items():  # equal share per game
                i = rng.choice(len(x), batch, replace=False)
                a, b = offsets[name]
                out = model(to_tensor(x[i]))[:, a:b]
                loss = loss + torch.nn.functional.cross_entropy(
                    out, torch.from_numpy(y[i])
                )
            loss.backward()
            opt.step()
            total += loss.item()
        log.append(round(total / steps, 4))
    feats = {k: v.clone() for k, v in model.backbone.features.state_dict().items()}
    return {"features": feats, "loss_per_epoch": log, "offsets": offsets}


def train_target(
    x,
    y,
    n_cls: int,
    base: dict | None,
    epochs: int,
    seed: int,
    batch: int = 48,
    warm_epochs: int = 1,
    base_lr_mult: float = 1.0,
):
    """Train one target model. With a base, the first ``warm_epochs`` train only the
    new answer layers; after that the base layers learn at ``base_lr_mult`` times the
    normal rate (0 keeps them frozen: the gentlest setting)."""
    import torch

    torch.manual_seed(seed)
    model = build(n_cls)
    warm = 0
    if base is not None:
        model.backbone.features.load_state_dict(base["features"], strict=True)
        warm = warm_epochs
    rng = np.random.default_rng(seed)
    head = list(model.backbone.classifier.parameters())
    feats = list(model.backbone.features.parameters())
    for ep in range(epochs):
        frozen = ep < warm or (base is not None and base_lr_mult <= 0)
        for p in feats:
            p.requires_grad = not frozen
        if ep in (0, warm):
            if frozen or base is None:
                groups = [{"params": head if frozen else model.parameters()}]
            else:
                groups = [
                    {"params": head},
                    {"params": feats, "lr": 1e-3 * base_lr_mult},
                ]
            opt = torch.optim.AdamW(groups, lr=1e-3, weight_decay=1e-4)
        model.train()
        order = rng.permutation(len(x))
        for s in range(0, len(order) - batch + 1, batch):
            i = order[s : s + batch]
            opt.zero_grad()
            loss = torch.nn.functional.cross_entropy(
                model(to_tensor(x[i])), torch.from_numpy(y[i])
            )
            loss.backward()
            opt.step()
    recalibrate(model, x, batch)
    return model


def recalibrate(model, x, batch: int = 48) -> None:
    """Same BatchNorm re-estimation AutoTeach's trainer runs (MobileNetV3's BN
    momentum is 0.01, so a short run otherwise collapses to one answer in eval)."""
    from bot_mmorpg.plugins.ai_training.runner import recalibrate_batchnorm

    recalibrate_batchnorm(
        model, ((to_tensor(x[s : s + batch]), None) for s in range(0, len(x), batch))
    )


def score(model, x, y, n_cls: int) -> dict:
    import torch

    from bot_mmorpg.plugins.ai_training import evaluation as ev

    model.eval()
    preds = []
    with torch.no_grad():
        for s in range(0, len(x), 128):
            preds.append(model(to_tensor(x[s : s + 128])).argmax(1).numpy())
    p = np.concatenate(preds)
    f1 = ev.macro_f1(y, p, n_cls)
    return {
        "macro_f1": round(float(f1["macro_f1"]), 4),
        "accuracy": round(float((p == y).mean()), 4),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--sources", nargs="+", default=[], help="sim=run[,run...] (globs ok)"
    )
    ap.add_argument("--target", required=True)
    ap.add_argument("--target-train", required=True)
    ap.add_argument("--target-test", required=True)
    ap.add_argument("--fractions", nargs="+", type=float, default=[1.0, 0.25])
    ap.add_argument("--seeds", nargs="+", type=int, default=[0, 1, 2])
    ap.add_argument("--epochs", type=int, default=6)
    ap.add_argument("--base-epochs", type=int, default=6)
    ap.add_argument(
        "--cap", type=int, default=2500, help="max pictures per source game"
    )
    ap.add_argument(
        "--base-file",
        help="reuse a saved backbone_features.pt instead of building a base",
    )
    ap.add_argument("--warm-epochs", type=int, default=1)
    ap.add_argument(
        "--base-lr-mult",
        type=float,
        default=1.0,
        help="learning rate of the base layers vs the new layers (0 = frozen)",
    )
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    if not a.base_file and not a.sources:
        raise SystemExit("give --sources or --base-file")
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    t0 = time.time()

    tasks = {}
    for spec in a.sources:
        sim, runs = spec.split("=", 1)
        if sim.split("_")[0] == a.target.split("_")[0]:
            raise SystemExit("the target game must not be a source (leave it out)")
        tasks[sim] = load_task(sim, runs_of(runs), a.cap, True, 0)
        print(
            f"source {sim}: {len(tasks[sim][1])} pictures {tasks[sim][0]}", flush=True
        )
    classes, xtr, ytr = load_task(a.target, runs_of(a.target_train), 0, True, 0)
    _, xte, yte = load_task(a.target, runs_of(a.target_test), 0, False, 0)
    n = len(classes)
    major = int(np.bincount(yte, minlength=n).argmax())
    from bot_mmorpg.plugins.ai_training import evaluation as ev

    guess = round(float(ev.macro_f1(yte, np.full_like(yte, major), n)["macro_f1"]), 4)
    print(
        f"target {a.target}: train {len(xtr)}, fresh test {len(xte)}, guessing {guess}",
        flush=True,
    )

    import torch

    if a.base_file:
        feats = torch.load(a.base_file, map_location="cpu", weights_only=True)
        base = {"features": feats, "loss_per_epoch": [], "file": a.base_file}
    else:
        base = pretrain_base(tasks, a.base_epochs, seed=1234)
        torch.save(base["features"], out / "backbone_features.pt")
    print(
        f"base built in {time.time() - t0:.0f}s, loss {base['loss_per_epoch']}",
        flush=True,
    )

    results = []
    for frac in a.fractions:
        for seed in a.seeds:
            x, y = fraction(xtr, ytr, frac, seed)
            row = {"fraction": frac, "seed": seed, "train_pictures": int(len(x))}
            for arm, b in (("zero", None), ("base", base)):
                m = train_target(
                    x,
                    y,
                    n,
                    b,
                    a.epochs,
                    seed,
                    warm_epochs=a.warm_epochs,
                    base_lr_mult=a.base_lr_mult,
                )
                row[arm] = score(m, xte, yte, n)
            row["gain"] = round(row["base"]["macro_f1"] - row["zero"]["macro_f1"], 4)
            results.append(row)
            print(json.dumps(row), flush=True)
            (out / "results.json").write_text(
                json.dumps({"partial": results}, indent=1)
            )

    summary = {}
    for frac in a.fractions:
        rs = [r for r in results if r["fraction"] == frac]
        summary[str(frac)] = {
            "zero_macro_f1": round(
                float(np.mean([r["zero"]["macro_f1"] for r in rs])), 4
            ),
            "base_macro_f1": round(
                float(np.mean([r["base"]["macro_f1"] for r in rs])), 4
            ),
            "mean_gain": round(float(np.mean([r["gain"] for r in rs])), 4),
            "base_won_seeds": sum(r["gain"] > 0 for r in rs),
            "seeds": len(rs),
        }
    report = {
        "experiment": "smartbase-b0",
        "architecture": ARCH,
        "input_size": SIZE,
        "sources": {
            k: {"classes": v[0], "pictures": int(len(v[1]))} for k, v in tasks.items()
        },
        "target": a.target,
        "target_classes": classes,
        "target_train_pictures": int(len(xtr)),
        "fresh_test_pictures": int(len(xte)),
        "guessing_macro_f1": guess,
        "epochs": a.epochs,
        "base_epochs": a.base_epochs,
        "base_loss_per_epoch": base["loss_per_epoch"],
        "base_file": a.base_file,
        "warm_epochs": a.warm_epochs,
        "base_lr_mult": a.base_lr_mult,
        "results": results,
        "summary": summary,
        "seconds": round(time.time() - t0),
    }
    (out / "results.json").write_text(json.dumps(report, indent=1))
    print(json.dumps({"summary": summary, "guessing": guess}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
