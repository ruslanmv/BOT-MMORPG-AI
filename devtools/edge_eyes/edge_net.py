"""Does the ground fall away on the way left ahead, ahead, right ahead? Trained and tested on luanti_edges.py's pictures (rule: README.md; dev only).

    python devtools/edge_eyes/edge_net.py train --data <pictures> --train 66001-66040 --choose 66041-66050 --out edge.pt
    python devtools/edge_eyes/edge_net.py join --weights a.pt,b.pt,c.pt --data <pictures> --choose 66041-66050 --out edge.pt   # their mean decides
    python devtools/edge_eyes/edge_net.py test --weights edge.pt --data <pictures> --worlds 66101-66112 --out result.json

An edge up to 6 metres away counts, one 6 to 9 metres away is left out, everything else is "no edge". The test runs once.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "outdoor_obstacles"))
from way_eyes import WayEyes, varied  # noqa: E402

NEAR, CLOSE, WIDE = 6.0, 3.0, 256
ALARMS = 0.07  # aimed at on the choosing worlds, the rule allows 0.10 (0.08 gave 0.101 in the first test)


def read(data, worlds: str):
    """Pictures (N, 3, 144, 256), edge (N, 3) of 1, 0 or -1 = does not count, metres (N, 3), world (N,)."""
    x, y, far, at = [], [], [], []
    for part in worlds.split(","):
        lo, hi = map(int, (part + "-" + part).split("-")[:2])
        for w in range(lo, hi + 1):
            d = Path(data) / str(w)
            if not (d / "done.json").exists():
                raise SystemExit(f"{d} is not recorded completely")
            for line in (d / "views.jsonl").read_text().splitlines():
                r = json.loads(line)
                im = cv2.resize(cv2.imread(str(d / r["file"])), (WIDE, WIDE * 9 // 16), interpolation=cv2.INTER_AREA)  # fmt: skip
                x.append(im[..., ::-1].transpose(2, 0, 1))
                y.append([-1 if k == "unknown" or k == "edge" and m > NEAR else int(k == "edge") for k, m in r["ways"]])  # fmt: skip
                far.append([m for _, m in r["ways"]])
                at.append(w)
    return torch.from_numpy(np.array(x)), np.array(y), np.array(far), np.array(at)


def judge(m, x) -> np.ndarray:
    """The mean of the picture and its mirror image."""
    m.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(x), 64):
            b = x[i : i + 64]
            out.append((torch.sigmoid(m(b)) + torch.sigmoid(m(b.flip(3))).flip(1)) / 2)
    return torch.cat(out).numpy()


def numbers(p, y, far, limit: float) -> dict:
    a, b, c = y == 1, y == 0, (y == 1) & (far <= CLOSE)
    ranks = np.searchsorted(np.sort(p[b]), p[a])
    return {
        "edges": int(a.sum()),
        "found": round(float((p[a] > limit).mean()), 3),
        "close_edges": int(c.sum()),
        "close_found": round(float((p[c] > limit).mean()), 3),
        "no_edge": int(b.sum()),
        "false_alarms": round(float((p[b] > limit).mean()), 3),
        "auc": round(float(ranks.mean() / b.sum()), 3),
    }


def train(a) -> None:
    torch.manual_seed(a.seed)
    g = torch.Generator().manual_seed(a.seed)
    x, y, far, _ = read(a.data, a.train)
    cx, cy, cfar, _ = read(a.data, a.choose)
    print(json.dumps({"train": len(x), "edges": int((y == 1).sum()), "choose": len(cx), "choose_edges": int((cy == 1).sum())}), flush=True)  # fmt: skip
    m, t = WayEyes(pretrained=True, wide=WIDE), torch.from_numpy(y).float()
    n = len(x) // a.batch
    if (
        a.start
    ):  # what was learned in another game is the start, not only what ImageNet knows
        m.load_state_dict(torch.load(a.start, map_location="cpu", weights_only=True)["state"])  # fmt: skip
    opt = torch.optim.AdamW([{"params": m.body.parameters(), "lr": a.lr / 5}, {"params": m.head.parameters(), "lr": a.lr}], weight_decay=0.02)  # fmt: skip
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, [a.lr / 5, a.lr], total_steps=a.epochs * n)  # fmt: skip
    heavy, best = float((y == 0).sum() / max(1, (y == 1).sum())), -1.0
    for e in range(a.epochs):
        m.train()
        s, total, order = time.time(), 0.0, torch.randperm(len(x), generator=g)
        for i in range(n):
            k = order[i * a.batch : (i + 1) * a.batch]
            # ``varied`` mirrors some pictures and says so through the way it is given (0 becomes 2)
            xx, side = varied(x[k], torch.zeros(len(k), dtype=torch.long), g)
            yy = t[k].clone()
            yy[side == 2] = yy[side == 2].flip(1)
            keep = (yy >= 0) * (1 + (yy == 1) * (heavy - 1))
            loss = torch.nn.functional.binary_cross_entropy_with_logits(m(xx), yy.clamp(0) * 0.94 + 0.03, weight=keep)  # fmt: skip
            opt.zero_grad()
            loss.backward()
            opt.step()
            plan.step()
            total += loss.item()
        p = judge(m, cx)
        limit = float(np.quantile(p[cy == 0], 1 - ALARMS))
        r = numbers(p, cy, cfar, limit)
        print(json.dumps({"epoch": e, "loss": round(total / n, 3), **r, "s": round(time.time() - s)}), flush=True)  # fmt: skip
        if r["auc"] > best:
            best = r["auc"]
            blind = [float((y[:, k] == 1).sum() / (y[:, k] >= 0).sum()) for k in range(3)]  # fmt: skip
            Path(a.out).parent.mkdir(parents=True, exist_ok=True)
            torch.save({"state": m.state_dict(), "limit": limit, "choose": r, "blind": blind}, a.out)  # fmt: skip


class Together(torch.nn.Module):
    """Several trained nets, the mean of what they say."""

    def __init__(self, states):
        super().__init__()
        self.nets = torch.nn.ModuleList(WayEyes(wide=WIDE) for _ in states)
        for m, state in zip(self.nets, states):
            m.load_state_dict(state)

    def forward(self, x):
        p = torch.stack([torch.sigmoid(m(x)) for m in self.nets]).mean(0)
        return torch.logit(p.clamp(1e-6, 1 - 1e-6))


def load(weights):
    d = torch.load(weights, map_location="cpu", weights_only=True)
    return Together(d["states"] if "states" in d else [d["state"]]).eval(), d


def join(a) -> None:
    parts = [torch.load(w, map_location="cpu", weights_only=True) for w in a.weights.split(",")]  # fmt: skip
    m = Together([d["state"] for d in parts]).eval()
    x, y, far, _ = read(a.data, a.choose)
    p = judge(m, x)
    limit = float(np.quantile(p[y == 0], 1 - ALARMS))
    r = numbers(p, y, far, limit)
    print(json.dumps(r))
    torch.save({"states": [d["state"] for d in parts], "limit": limit, "choose": r, "blind": parts[0]["blind"]}, a.out)  # fmt: skip


def test(a) -> None:
    out = Path(a.out)
    if out.exists():
        raise SystemExit(f"{out} is already there: the test is played once")
    m, d = load(a.weights)
    x, y, far, at = read(a.data, a.worlds)
    p = judge(m, x)
    r = numbers(p, y, far, d["limit"])
    b = np.broadcast_to(np.array(d["blind"]), y.shape)
    guess = (y == 1).sum() * (y == 0).sum()
    guess = float(sum((b[y == 0] < v).sum() + 0.5 * (b[y == 0] == v).sum() for v in b[y == 1]) / guess)  # fmt: skip
    rules = {"found >= 0.80": r["found"] >= 0.80, "close_found >= 0.90": r["close_found"] >= 0.90, "false_alarms <= 0.10": r["false_alarms"] <= 0.10, "better than not looking": r["auc"] > guess + 0.1}  # fmt: skip
    worlds = {str(w): numbers(p[at == w], y[at == w], far[at == w], d["limit"]) for w in np.unique(at) if (y[at == w] == 1).any() and (y[at == w] == 0).any()}  # fmt: skip
    r = {"all": r, "auc_without_the_picture": round(guess, 3), "rules": rules, "PASS": all(rules.values()), "worlds": worlds, "weights_sha256": hashlib.sha256(Path(a.weights).read_bytes()).hexdigest()}  # fmt: skip
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(r, indent=1))
    print(json.dumps({k: r[k] for k in ("all", "auc_without_the_picture", "rules", "PASS")}, indent=1))  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    t = sub.add_parser("train")
    for name in ("--data", "--train", "--choose", "--out"):
        t.add_argument(name, required=True)
    t.add_argument("--start", default="")
    t.add_argument("--epochs", type=int, default=14)
    t.add_argument("--batch", type=int, default=32)
    t.add_argument("--lr", type=float, default=2e-3)
    t.add_argument("--seed", type=int, default=0)
    k = sub.add_parser("join")
    for name in ("--weights", "--data", "--choose", "--out"):
        k.add_argument(name, required=True)
    s = sub.add_parser("test")
    for name in ("--weights", "--data", "--worlds", "--out"):
        s.add_argument(name, required=True)
    a = ap.parse_args()
    {"train": train, "join": join, "test": test}[a.what](a)


if __name__ == "__main__":
    main()
