"""Does a physical target make wall eyes need less data? (the owner, 2026-12-29: "physics reduces the degrees of freedom: simpler,
smaller models, faster training"). Three ways to say "she will be stuck soon", on the same Genshin feature dataset, areas and rule as
learning_lab/eyes_from_luanti.py (teleported runs left out; train / calibration at 6 % false alarms / test areas):

  classify   a small CNN learns stuck within 2.5 s, yes or no (as today)
  ttc        the same CNN learns the TIME TO CONTACT in seconds (until the next wall/climb incident, capped at 5 s);
             "closed" = predicted time under 2.5 s. One physical number instead of a yes/no
  looming    no learning at all: how fast the middle of the picture grows between the picture half a second before and now
             (optical flow divergence; flies and drivers judge time to contact this way)

classify and ttc are trained on 10, 25, 50 and 100 % of the training RUNS (whole runs, so neighbouring pictures stay together).
Offline, GPU; nothing steers.

    python devtools/learning_lab/physics_eyes.py --data .dev-data/datasets/genshin-walk --runs .dev-data/game_sessions --out .dev-data/learning-lab/physics-eyes
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path[:0] = [
    str(HERE),
    str(HERE.parents[0] / "outdoor_obstacles"),
    str(HERE.parents[0] / "windows_pc"),
]
import eyes_from_luanti as ef  # noqa: E402
import student_stuck as s2  # noqa: E402
import way_eyes as we  # noqa: E402

CAP, SOON = 5.0, 2.5


def lines(f: Path) -> list:
    return (
        [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        if f.exists()
        else []
    )


def ttc_of(t: float, incidents: list) -> float:
    """Seconds until the next wall/climb incident after t, capped at CAP (CAP = nothing soon)."""
    later = [e["t"] - t for e in incidents if e["t"] > t]
    return float(min(min(later), CAP)) if later else CAP


def looming(prev, cur) -> float:
    """Mean divergence of the optical flow in the middle of the picture (expansion = something coming closer)."""
    a = cv2.cvtColor(cv2.resize(prev, (160, 90)), cv2.COLOR_BGR2GRAY)
    b = cv2.cvtColor(cv2.resize(cur, (160, 90)), cv2.COLOR_BGR2GRAY)
    f = cv2.calcOpticalFlowFarneback(a, b, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    du = np.gradient(f[..., 0], axis=1)
    dv = np.gradient(f[..., 1], axis=0)
    return float((du + dv)[25:70, 40:120].mean())


def load(data: Path, runs: Path):
    pics, ttc, loom, run_of, area_of = [], [], [], [], []
    dirs = sorted(d for d in data.iterdir() if (d / "labels.jsonl").exists())
    areas = {d.name: ef.area_of(runs, d.name) for d in dirs}
    for d in dirs:
        if areas[d.name] is None:
            continue
        incidents = lines(runs / d.name / "not_walking.jsonl")
        rows = lines(d / "labels.jsonl")
        by_t = {round(r["t"], 2): r for r in rows}
        for r in rows:
            usable = r.get("stuck_2s") or (
                (r.get("walking_hud") or 0) >= 0.55 and (r.get("moved_2s") or 0) > 1.0
            )
            prev_r = by_t.get(round(r["t"] - 0.5, 2))
            if not usable or prev_r is None:
                continue
            cur, prev = (
                cv2.imread(str(d / r["frame"])),
                cv2.imread(str(d / prev_r["frame"])),
            )
            if cur is None or prev is None:
                continue
            pics.append(s2.pic(cur))
            ttc.append(ttc_of(r["t"], incidents))
            loom.append(looming(prev, cur))
            run_of.append(d.name)
            area_of.append(areas[d.name])
    return (
        np.stack(pics),
        np.array(ttc, np.float32),
        np.array(loom),
        np.array(run_of),
        areas,
        np.array(area_of, dtype=object),
    )


def train(x, target, kind: str, dev, epochs: int = 12, seed: int = 0):
    torch.manual_seed(seed)
    np.random.seed(seed)
    m = s2.net().to(dev)
    opt = torch.optim.AdamW(m.parameters(), 1e-3, weight_decay=1e-4)
    X = torch.tensor(x).permute(0, 3, 1, 2)
    y = torch.tensor(target, dtype=torch.float32)
    soon = (target < SOON) if kind == "ttc" else (target > 0.5)
    pos = torch.tensor(max(1.0, float((~soon).sum() / max(1, soon.sum()))), device=dev)
    w = torch.where(torch.tensor(soon), pos.cpu(), torch.tensor(1.0))
    for _ in range(epochs):
        for _ in range(max(1, len(x) // 128)):
            i = np.random.randint(0, len(x), 128)
            out = m(X[i].to(dev).float() / 127.5 - 1)[:, 0]
            if (
                kind == "ttc"
            ):  # regress time to contact (scaled to 0..1), more weight where contact comes soon
                loss = (w[i].to(dev) * (out - y[i].to(dev) / CAP) ** 2).mean()
            else:
                loss = torch.nn.functional.binary_cross_entropy_with_logits(
                    out, y[i].to(dev), pos_weight=pos
                )
            opt.zero_grad()
            loss.backward()
            opt.step()
    return m.eval()


@torch.no_grad()
def score(m, x, kind: str, dev) -> np.ndarray:
    X = torch.tensor(x).permute(0, 3, 1, 2)
    out = np.concatenate(
        [
            m(X[i : i + 256].to(dev).float() / 127.5 - 1)[:, 0].cpu().numpy()
            for i in range(0, len(X), 256)
        ]
    )
    return -out if kind == "ttc" else out  # higher = closer to a wall


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--runs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--alarms", type=float, default=0.06)
    a = ap.parse_args(argv)
    import gentle

    gentle.begin("physics eyes: classify vs time to contact vs looming")
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    x, ttc, loom, run_of, areas, area_of = load(a.data, a.runs)
    held, cal = ef.split(areas), ef.calibration(areas)
    te = np.array([ar in held for ar in area_of])
    ca = np.array([ar in cal for ar in area_of]) & ~te
    tr = ~te & ~ca
    soon = (ttc < SOON).astype(np.float32)
    report = {"pictures": int(len(x)), "soon": int(soon.sum()), "test_pictures": int(te.sum()), "test_soon": int(soon[te].sum()),
              "train_runs": int(len(set(run_of[tr])))}  # fmt: skip

    def rate(p):
        limit = we.limit_for(p[ca], soon[ca], a.alarms)
        r = we.numbers(p[te], soon[te], limit)
        return {k: r[k] for k in ("not_open_found", "open_called_not_open", "auc")}

    report["looming_no_learning"] = rate(loom)
    train_runs = sorted(set(run_of[tr]))
    rng = np.random.default_rng(0)
    order = list(rng.permutation(train_runs))
    for share in (0.10, 0.25, 0.50, 1.00):
        keep = set(order[: max(1, round(share * len(order)))])
        idx = np.where(tr & np.isin(run_of, list(keep)))[0]
        for kind, target in (("classify", soon), ("ttc", ttc)):
            m = train(x[idx], target[idx], kind, dev)
            report[f"{kind}_{int(share * 100)}pct"] = rate(score(m, x, kind, dev)) | {
                "train_pictures": int(len(idx))
            }
            print(
                json.dumps(
                    {
                        f"{kind}_{int(share * 100)}pct": report[
                            f"{kind}_{int(share * 100)}pct"
                        ]
                    }
                ),
                flush=True,
            )
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
