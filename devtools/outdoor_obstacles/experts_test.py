"""Small test: can one pair of eyes serve two experts (walls, edges)? Rule: docs/experts-design.md, written before the first run.

    python devtools/outdoor_obstacles/experts_test.py run --data .dev-data/nav_data/luanti-ground --seed 0 --out <folder>
    python devtools/outdoor_obstacles/experts_test.py verdict --runs <folder>
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import torch
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check import read  # noqa: E402
from way_eyes import WAYS, WayEyes, folders, limit_for, numbers  # noqa: E402

EXPERTS = ("wall", "edge")
TRAIN, CHOOSE, TEST = "21001-21024", "21041-21044", "21193-21198"
CLOSE, FASTER = 0.02, 0.7


def pictures(data, worlds):
    """Every picture once: (pictures, answers[picture, expert, way], known[picture, way])."""
    by = {}
    for r in read(folders(data, worlds)):
        by.setdefault(r["path"], []).append(r)
    x = np.zeros((len(by), 3, 144, 256), np.uint8)
    y = np.zeros((len(by), len(EXPERTS), 3), np.float32)
    known = np.zeros((len(by), 3), np.float32)
    for i, (path, rows) in enumerate(by.items()):
        im = cv2.resize(cv2.imread(path), (256, 144), interpolation=cv2.INTER_AREA)
        x[i] = im[..., ::-1].transpose(2, 0, 1)
        for r in rows:
            k = WAYS.index(r["rel"])
            known[i, k] = 1
            for e, name in enumerate(EXPERTS):
                y[i, e, k] = r["label"] == name
    return torch.from_numpy(x), torch.from_numpy(y), torch.from_numpy(known)


class Eyes(nn.Module):
    """One body (the eyes) and one small head for each expert."""

    def __init__(self, experts):
        super().__init__()
        first = WayEyes(pretrained=True)
        self.body, self.mean, self.std = first.body, first.mean, first.std
        self.heads = nn.ModuleDict({n: WayEyes().head for n in experts})

    def see(self, x):
        return self.body((x.float() / 255 - self.mean) / self.std)

    def forward(self, x):
        seen = self.see(x)
        return torch.stack([h(seen) for h in self.heads.values()], 1)


def loss_of(said, y, known):
    k = known[:, None].expand_as(y)
    heavy = ((k * (1 - y)).sum((0, 2)) / (k * y).sum((0, 2)).clamp(min=1)).clamp(1, 10)[None, :, None]  # fmt: skip
    each = nn.functional.binary_cross_entropy_with_logits(said, y * 0.9 + 0.05, weight=1 + y * (heavy - 1), reduction="none")  # fmt: skip
    return (each * k).sum() / k.sum()


def fit(m, parts, x, y, known, g, epochs=3, batch=48, body=True):
    groups = [{"params": m.heads.parameters(), "lr": 1e-3}]
    if body:
        groups.append({"params": m.body.parameters(), "lr": 2e-4})
    opt = torch.optim.AdamW(groups, weight_decay=0.02)
    steps = epochs * (len(x) // batch)
    plan = torch.optim.lr_scheduler.OneCycleLR(opt, [q["lr"] for q in groups], total_steps=steps)  # fmt: skip
    for _ in range(epochs):
        m.train()
        if not body:
            m.body.eval()  # frozen eyes: the older expert must not change
        for k in torch.randperm(len(x), generator=g)[: len(x) // batch * batch].split(batch):  # fmt: skip
            xx, yy, kk = x[k].float(), y[k][:, parts], known[k]
            f = torch.rand(len(k), generator=g) < 0.5
            xx[f], yy, kk = xx[f].flip(3), torch.where(f[:, None, None], yy.flip(2), yy), torch.where(f[:, None], kk.flip(1), kk)  # fmt: skip
            xx = (xx * (0.6 + 0.8 * torch.rand(len(k), 3, 1, 1, generator=g))).clamp(0, 255)  # fmt: skip
            if body:
                said = m(xx)
            else:
                with torch.no_grad():
                    seen = m.see(xx)
                said = torch.stack([h(seen) for h in m.heads.values()], 1)
            opt.zero_grad()
            loss_of(said, yy, kk).backward()
            opt.step()
            plan.step()
    return m


@torch.no_grad()
def answers(m, x):
    m.eval()
    return torch.cat([torch.sigmoid(m(b)) for b in x.split(64)])


def judge(m, parts, choose, test):
    out = {}
    pc, pt = answers(m, choose[0]), answers(m, test[0])
    for i, e in enumerate(parts):
        kc, kt = choose[2] > 0, test[2] > 0
        limit = limit_for(pc[:, i][kc].numpy(), choose[1][:, e][kc].numpy())
        out[EXPERTS[e]] = numbers(pt[:, i][kt].numpy(), test[1][:, e][kt].numpy(), limit)  # fmt: skip
    return out


@torch.no_grad()
def seconds(models, x, times=60):
    for m in models:
        m.eval()
    took = []
    for i in range(times):
        t = time.perf_counter()
        for m in models:
            m(x[i % len(x)][None])
        took.append(time.perf_counter() - t)
    return float(np.median(took))


def run(a):
    sets = [pictures(a.data, w) for w in (a.train, a.choose, a.test)]
    print(json.dumps({"pictures": [len(s[0]) for s in sets]}), flush=True)
    r, nets, t = {"seed": a.seed}, {}, time.time()
    for name, parts in (("wall", [0]), ("edge", [1]), ("shared", [0, 1])):
        torch.manual_seed(a.seed)
        g = torch.Generator().manual_seed(a.seed)
        nets[name] = fit(Eyes([EXPERTS[p] for p in parts]), parts, *sets[0], g)
        r[name] = judge(nets[name], parts, *sets[1:])
        print(json.dumps({name: r[name], "s": round(time.time() - t)}), flush=True)
    # a new expert on eyes that learned walls only, and are not changed any more
    torch.manual_seed(a.seed)
    late = Eyes(["edge"])
    late.body.load_state_dict(nets["wall"].body.state_dict())
    g = torch.Generator().manual_seed(a.seed)
    r["added"] = judge(fit(late, [1], *sets[0], g, body=False), [1], *sets[1:])
    one = sets[2][0]
    r["seconds_two_networks"] = seconds([nets["wall"], nets["edge"]], one)
    r["seconds_shared"] = seconds([nets["shared"]], one)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{a.seed}.json").write_text(json.dumps(r))
    print(json.dumps(r), flush=True)


def verdict(runs) -> dict:
    mean = lambda *w: float(np.mean([r[w[0]][w[1]]["auc"] for r in runs]))  # noqa: E731
    alone = {e: mean(e, e) for e in EXPERTS}
    shared = {e: mean("shared", e) for e in EXPERTS}
    time_share = float(np.mean([r["seconds_shared"] / r["seconds_two_networks"] for r in runs]))  # fmt: skip
    added = mean("added", "edge")
    return {
        "seeds": len(runs),
        "alone": alone,
        "shared": shared,
        "added_edge": added,
        "time_share": time_share,
        "shared_passes": len(runs) == 3
        and all(shared[e] >= alone[e] - CLOSE for e in EXPERTS)
        and time_share <= FASTER,
        "adding_passes": len(runs) == 3 and added >= alone["edge"] - CLOSE,
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    s = p.add_subparsers(dest="what", required=True)
    q = s.add_parser("run")
    q.add_argument("--data", required=True)
    q.add_argument("--seed", type=int, required=True)
    q.add_argument("--out", required=True)
    q.add_argument("--train", default=TRAIN)
    q.add_argument("--choose", default=CHOOSE)
    q.add_argument("--test", default=TEST)
    q = s.add_parser("verdict")
    q.add_argument("--runs", required=True)
    a = p.parse_args()
    if a.what == "run":
        return run(a)
    runs = [json.loads(f.read_text()) for f in sorted(Path(a.runs).glob("*.json"))]
    print(json.dumps(verdict(runs), indent=1))


if __name__ == "__main__":
    main()
