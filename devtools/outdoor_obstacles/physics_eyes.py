"""Do eyes learn from fewer pictures when they are asked for a physical quantity (how far is it) instead of open or closed?

    python devtools/outdoor_obstacles/physics_eyes.py train --data D --worlds 8 --ask metres --seed 0 --out F
    python devtools/outdoor_obstacles/physics_eyes.py exam --data D --runs F... --out R

Same pictures, same network, same number of steps. "closed" gets one yes or no per way. "metres" gets four: closed within 1, 2, 3 and 4.5 m.
Both are examined on the same question: is this way closed? Rule and result: docs/math-autonomous-play.md, "Physics as structure".
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parent))
import way_eyes as we  # noqa: E402

FIRST, EXAM = 21161, "21001-21048"  # the training worlds start here
WITHIN = (1.0, 2.0, 3.0, 4.5)


def asked(ask: str) -> tuple:
    return WITHIN if ask == "metres" else WITHIN[-1:]


def answers(rows, ask: str) -> torch.Tensor:
    """(N, questions): 1 where the way is closed within so many metres."""
    far = np.array([r["metres"] if r["label"] != "open" else 99.0 for r in rows])
    return torch.from_numpy((far[:, None] <= np.array(asked(ask))[None]).astype(np.float32))  # fmt: skip


def network(ask: str, pretrained: bool):
    m = we.WayEyes(pretrained=pretrained)
    m.head[-1] = nn.Linear(64, len(we.WAYS) * len(asked(ask)))
    return m


def out(m, x, way):
    s = m(x).view(len(x), len(we.WAYS), -1)
    return s[torch.arange(len(x)), way]


def train(a) -> None:
    torch.manual_seed(a.seed)
    g = torch.Generator().manual_seed(a.seed)
    t = time.time()
    x, way, _, rows = we.pictures(a.data, f"{FIRST}-{FIRST + a.worlds - 1}")
    y = answers(rows, a.ask)
    share = y.mean(0).clamp(0.02, 0.98)
    heavy = (1 - share) / share  # yes and no weigh the same for every question
    m = network(a.ask, True)
    opt = torch.optim.AdamW([{"params": m.body.parameters(), "lr": a.lr / 5}, {"params": m.head.parameters(), "lr": a.lr}], weight_decay=0.02)  # fmt: skip
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, [a.lr / 5, a.lr], total_steps=a.steps)  # fmt: skip
    m.train()
    for _ in range(a.steps):
        k = torch.randint(len(x), (32,), generator=g)
        xx, ww = we.varied(x[k], way[k], g)
        z = y[k]
        loss = nn.functional.binary_cross_entropy_with_logits(out(m, xx, ww), z * 0.9 + 0.05, weight=1 + z * (heavy - 1))  # fmt: skip
        opt.zero_grad()
        loss.backward()
        opt.step()
        plan.step()
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state": m.state_dict(), "ask": a.ask, "worlds": a.worlds, "seed": a.seed}, a.out)  # fmt: skip
    print(json.dumps({"ask": a.ask, "worlds": a.worlds, "seed": a.seed, "answers": len(x), "s": round(time.time() - t)}), flush=True)  # fmt: skip


def auc(p, s) -> float:
    a, b = p[s == 1], np.sort(p[s == 0])
    low, high = np.searchsorted(b, a, "left"), np.searchsorted(b, a, "right")
    return float((low + high).sum() / 2 / (len(a) * len(b)))


@torch.no_grad()
def exam(a) -> None:
    if Path(a.out).exists():
        raise SystemExit(f"{a.out} is already there: the exam is played once")
    x, way, shut, rows = we.pictures(a.data, EXAM)
    s, world = shut.numpy(), np.array([Path(r["path"]).parent.name for r in rows])
    got = {}
    for f in a.runs:
        d = torch.load(f, map_location="cpu", weights_only=True)
        m = network(d["ask"], False)
        m.load_state_dict(d["state"])
        m.eval()
        p = torch.cat([out(m, x[i : i + 64], way[i : i + 64])[:, -1] for i in range(0, len(x), 64)])  # fmt: skip
        got.setdefault((d["worlds"], d["ask"]), []).append(p.numpy())
    sizes = sorted({w for w, _ in got})
    mean = lambda ps, k: float(np.mean([auc(p[k], s[k]) for p in ps]))  # noqa: E731
    every, dice = np.arange(len(s)), np.random.default_rng(0)
    where = [np.flatnonzero(world == w) for w in np.unique(world)]
    draws = [np.concatenate([where[i] for i in dice.integers(len(where), size=len(where))]) for _ in range(500)]  # fmt: skip
    r = {"exam answers": len(s), "closed": int(s.sum()), "sizes": {}}
    for n in sizes:
        c, m = got[n, "closed"], got[n, "metres"]
        more = [mean(m, k) - mean(c, k) for k in draws]
        r["sizes"][n] = {"closed": round(mean(c, every), 4), "metres": round(mean(m, every), 4), "gain": round(mean(m, every) - mean(c, every), 4),
                         "above_zero": float(np.mean(np.array(more) > 0)), "each": {"closed": [round(auc(p, s), 4) for p in c], "metres": [round(auc(p, s), 4) for p in m]}}  # fmt: skip
    q = r["sizes"]
    r["PASS"] = bool(q[8]["gain"] >= 0.01 and q[8]["above_zero"] >= 0.95)
    r["half the worlds are enough"] = {n: q[n]["metres"] >= q[2 * n]["closed"] for n in sizes if 2 * n in q}  # fmt: skip
    Path(a.out).write_text(json.dumps(r, indent=1))
    print(json.dumps(r, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="what", required=True)
    t = sub.add_parser("train")
    t.add_argument("--worlds", type=int, required=True)
    t.add_argument("--ask", choices=["closed", "metres"], required=True)
    t.add_argument("--seed", type=int, default=0)
    t.add_argument("--steps", type=int, default=500)
    t.add_argument("--lr", type=float, default=2e-3)
    e = sub.add_parser("exam")
    e.add_argument("--runs", nargs="+", required=True)
    for p in (t, e):
        p.add_argument("--data", required=True)
        p.add_argument("--out", required=True)
    a = ap.parse_args()
    {"train": train, "exam": exam}[a.what](a)


if __name__ == "__main__":
    main()
